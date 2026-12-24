"""Keep one Dot connected and up to date."""

import asyncio
import logging
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any

from homeassistant.components.homeassistant.exposed_entities import (
    async_listen_entity_updates,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_STATE_CHANGED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
)
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.json import json_dumps
from homeassistant.helpers.service import async_get_all_descriptions
from homeassistant.util import dt as dt_util

from . import home
from .connection import Connection, Refused, Unreachable, WrongDot, find
from .const import ASSISTANT, CONF_KEY, CONF_PIN, DOMAIN

_LOGGER = logging.getLogger(__name__)

# The Dot sends a ping every 25 seconds.
SILENCE = 80
RETRY = (1, 2, 5, 10, 20, 30)
# A link that held this long was a good one, so the next try is soon again.
HELD = 10
# After about this many failures the Dot may have a new address.
LOST = 8
# Many entities can change at once, such as while Home Assistant starts.
BETWEEN_LISTS = 2
# The Dot gives up on its music player after 12 seconds.
DONE = 15
# New entities are named after the area of their device too, and its name has
# the room already. So it gets its area once they are there.
NAMED = 5
REGISTRIES = (
    ar.EVENT_AREA_REGISTRY_UPDATED,
    dr.EVENT_DEVICE_REGISTRY_UPDATED,
    er.EVENT_ENTITY_REGISTRY_UPDATED,
    fr.EVENT_FLOOR_REGISTRY_UPDATED,
)


type EchoConfigEntry = ConfigEntry[Link]


@callback
def register(
    hass: HomeAssistant, entry: EchoConfigEntry, told: dict[str, Any] | None = None
) -> dr.DeviceEntry:
    """Its address can change, and what it is itself it tells once it is connected."""
    data, told = entry.data, told or {}
    devices, identifiers = dr.async_get(hass), {(DOMAIN, data[CONF_PIN])}
    more = {}
    if version := told.get("version"):
        more["sw_version"] = version
    if model := told.get("model"):
        more["model"] = model
    elif devices.async_get_device(identifiers) is None:
        # Only a Dot can have software that doesn't tell.
        more["model"] = "Echo Dot (5th generation)"
    return devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers=identifiers,
        manufacturer="Amazon",
        name=entry.title,
        configuration_url=f"https://{data[CONF_HOST]}:{data[CONF_PORT]}/",
        **more,
    )


class Link:
    """The connection of one config entry, for as long as it is loaded."""

    def __init__(self, hass: HomeAssistant, entry: EchoConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._own = entry.entry_id
        # Sent when there is a new state, and when something happens.
        self.signal = f"{DOMAIN}_{entry.entry_id}_state"
        self.happened = f"{DOMAIN}_{entry.entry_id}_event"
        # What the Dot last told about itself, and when. None without a link.
        self.state: dict[str, Any] | None = None
        self.told: datetime | None = None
        self._room: str | None = None
        self._calls = 0
        self._doing: dict[int, asyncio.Future[bool | None]] = {}
        self._known: set[str] = set()
        self._replies: list[str] = []
        self._changed: dict[str, None] = {}
        # The last line about each, since the list.
        self._sent: dict[str, str] = {}
        self._relist = True
        self._listed = float("-inf")
        self._session = 0
        self._wake = asyncio.Event()
        self._since = float("inf")
        self.connected = False

    async def run(self) -> None:
        """Connect again whenever the link ends, until the Dot wants a new pairing."""
        loop = asyncio.get_running_loop()
        failures, gone = 0, False
        # What is in the log already, so as not to fill it.
        said = ""
        while True:
            self._since = float("inf")
            try:
                if gone and failures % LOST == 0:
                    await self._search()
                gone = False
                await self._serve()
            except Refused as error:
                if str(error) == "key":
                    # Paired anew or disconnected on the Dot's page.
                    _LOGGER.warning("The Dot refused the link: %s", error)
                    self.entry.async_start_reauth(self.hass)
                    return
                if repr(error) != said:
                    said = repr(error)
                    # A new pairing would be refused just the same.
                    _LOGGER.error(
                        "The Dot refused the link (%s). Update its software and this integration, "
                        "so that both speak the same version", error,
                    )
            except (Unreachable, WrongDot) as error:
                if failures == 0:
                    _LOGGER.info("The Dot cannot be reached: %r", error)
                gone = True
            except (OSError, EOFError, TimeoutError, ValueError, asyncio.LimitOverrunError) as error:
                _LOGGER.info("The link to the Dot ended: %r", error)
            except Exception as error:
                if repr(error) != said:
                    said = repr(error)
                    _LOGGER.exception("The link to the Dot failed. It is tried again")
            if loop.time() - self._since > HELD:
                failures, said = 0, ""
            failures += 1
            await asyncio.sleep(RETRY[min(failures, len(RETRY)) - 1])

    async def _search(self) -> None:
        data = self.entry.data
        if host := await find(data[CONF_HOST], data[CONF_PORT], data[CONF_PIN]):
            _LOGGER.info("The Dot has moved to %s", host)
            self.hass.config_entries.async_update_entry(
                self.entry, data={**data, CONF_HOST: host}
            )

    async def _serve(self) -> None:
        data = self.entry.data
        connection = await Connection.open(data[CONF_HOST], data[CONF_PORT], data[CONF_PIN])
        stop: list[Callable[[], None]] = []
        try:
            welcome = await connection.hello(data[CONF_KEY], self.hass.config.location_name)
            self._room = welcome.get("room")
            # Reading these takes a moment, so not during the first request.
            await async_get_all_descriptions(self.hass)
            self._session += 1
            self._relist = True
            self._listed = float("-inf")
            self._replies.clear()
            self._changed.clear()
            self._wake.set()
            listen = self.hass.bus.async_listen
            stop = [listen(event, self._registry) for event in REGISTRIES]
            stop.append(listen(EVENT_STATE_CHANGED, self._state))
            stop.append(async_listen_entity_updates(self.hass, ASSISTANT, self._registry))
            self.connected = True
            self._since = asyncio.get_running_loop().time()
            async with asyncio.TaskGroup() as group:
                group.create_task(self._send(connection))
                group.create_task(self._receive(connection))
        except BaseExceptionGroup as errors:
            raise _first(errors) from None
        finally:
            self.connected = False
            for remove in stop:
                remove()
            self._forget()
            await connection.close()

    @callback
    def _registry(self, _event: Event | None = None) -> None:
        self._relist = True
        self._wake.set()

    @callback
    def _state(self, event: Event) -> None:
        entity_id = event.data["entity_id"]
        new, old = event.data["new_state"], event.data["old_state"]
        if entity_id in self._known and new is not None:
            # A new name is in the state too, for those without an entry.
            if old is not None and old.name != new.name:
                self._relist = True
            self._changed[entity_id] = None
        elif entity_id in self._known or (
            old is None and home.exposed(self.hass, self._own, entity_id)
        ):
            self._relist = True
        else:
            return
        self._wake.set()

    async def _send(self, connection: Connection) -> None:
        loop = asyncio.get_running_loop()
        while True:
            await self._wake.wait()
            self._wake.clear()
            replies, self._replies = self._replies, []
            changed, self._changed = self._changed, {}
            due = self._listed + BETWEEN_LISTS
            if self._relist and loop.time() >= due:
                self._relist = False
                self._listed = loop.time()
                lines, self._known = home.everything(self.hass, self._own)
                self._sent.clear()
            else:
                lines = self._news(changed)
                if self._relist:
                    loop.call_at(due, self._wake.set)
            # The changes first, so a result finds them there.
            await connection.send(*lines, *replies)
            # A busy sensor waits, and only its latest value is sent.
            if not replies and lines:
                await self._pause()

    def _news(self, changed: Iterable[str]) -> list[str]:
        """Many changes are in something that the Dot is not told, such as when
        a sensor was last heard."""
        lines = []
        for entity_id in changed:
            if not (state := self.hass.states.get(entity_id)):
                continue
            line = home.update(state)
            if line is None:
                # The next list leaves it out.
                self._relist = True
            elif self._sent.get(entity_id) != line:
                self._sent[entity_id] = line
                lines.append(line)
        return lines

    async def _pause(self) -> None:
        """A tenth of a second, unless a reply is ready before."""
        for _ in range(10):
            if self._replies:
                return
            await asyncio.sleep(0.01)

    async def _receive(self, connection: Connection) -> None:
        while True:
            async with asyncio.timeout(SILENCE):
                message = await connection.receive()
            match message.get("type"):
                case "ping":
                    self._reply({"type": "pong"})
                case "call" | "actions":
                    # It is finished even if the link ends before.
                    self.hass.async_create_task(self._answer(message, self._session))
                case "echo":
                    self._show(message)
                case "event":
                    name, what = message.get("name"), message.get("what")
                    async_dispatcher_send(self.hass, self.happened, name, what)
                case "did":
                    done = self._doing.get(message.get("call"))
                    if done and not done.done():
                        done.set_result(message.get("ok") is True)

    @callback
    def _show(self, state: dict[str, Any]) -> None:
        if self.state is None:
            register(self.hass, self.entry, state)
            # Only the first time. Later it is where the user has put it.
            if not er.async_entries_for_config_entry(er.async_get(self.hass), self._own):
                self.entry.async_on_unload(async_call_later(self.hass, NAMED, self._place))
        self.state, self.told = state, dt_util.utcnow()
        async_dispatcher_send(self.hass, self.signal)

    @callback
    def _place(self, _now: datetime) -> None:
        """In the area with the name of its room, if there is one."""
        device = register(self.hass, self.entry)
        area = ar.async_get(self.hass).async_get_area_by_name(self._room or "")
        if area and device.area_id is None:
            dr.async_get(self.hass).async_update_device(device.id, area_id=area.id)

    @callback
    def _forget(self) -> None:
        for done in self._doing.values():
            if not done.done():
                done.set_result(None)
        if self.state is not None:
            self.state = None
            async_dispatcher_send(self.hass, self.signal)

    async def do(self, what: str, **more: Any) -> None:
        """Have the Dot do something itself, and wait until it has."""
        done: bool | None = None
        if self.state is not None:
            self._calls += 1
            call = self._calls
            waits = self._doing[call] = asyncio.get_running_loop().create_future()
            self._reply({"type": "do", "call": call, "what": what, **more})
            try:
                async with asyncio.timeout(DONE):
                    done = await waits
            except TimeoutError:
                done = False
            finally:
                del self._doing[call]
        if not done:
            key = "not_connected" if done is None else "not_done"
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=key)

    @callback
    def _reply(self, message: dict[str, Any]) -> None:
        self._replies.append(json_dumps(message))
        self._wake.set()

    async def _answer(self, message: dict[str, Any], session: int) -> None:
        try:
            if message["type"] == "actions":
                result = await home.actions(self.hass, self._own, message["id"])
            else:
                result = await home.run_all(self.hass, self._own, message["steps"])
        except Exception:
            _LOGGER.exception("A request from the Dot failed")
            result = {"ok": False, "error": "unexpected failure, see the Home Assistant log"}
        # The Dot counts its calls anew after a restart.
        if session == self._session:
            self._reply({"type": "result", "call": message.get("call"), **result})


def _first(errors: BaseExceptionGroup) -> BaseException:
    error: BaseException = errors
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return error
