"""Keep one Dot connected and up to date."""

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from homeassistant.components.homeassistant.exposed_entities import (
    async_listen_entity_updates,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, EVENT_STATE_CHANGED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
)
from homeassistant.helpers.json import json_dumps
from homeassistant.helpers.service import async_get_all_descriptions

from . import home
from .connection import Connection, Refused, Unreachable, WrongDot, find
from .const import ASSISTANT, CONF_KEY, CONF_PIN

_LOGGER = logging.getLogger(__name__)

# The Dot sends a ping every 25 seconds.
SILENCE = 80
RETRY = (1, 2, 5, 10, 20, 30)
# After about this many failures the Dot may have a new address.
LOST = 8
# Many entities can change at once, such as while Home Assistant starts.
BETWEEN_LISTS = 2
REGISTRIES = (
    ar.EVENT_AREA_REGISTRY_UPDATED,
    dr.EVENT_DEVICE_REGISTRY_UPDATED,
    er.EVENT_ENTITY_REGISTRY_UPDATED,
    fr.EVENT_FLOOR_REGISTRY_UPDATED,
)


class Link:
    """The connection of one config entry, for as long as it is loaded."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._hass = hass
        self._entry = entry
        self._known: set[str] = set()
        self._replies: list[str] = []
        self._changed: dict[str, None] = {}
        self._relist = True
        self._listed = float("-inf")
        self._session = 0
        self._wake = asyncio.Event()
        self.connected = False

    async def run(self) -> None:
        failures = 0
        while True:
            try:
                await self._serve()
            except Refused as error:
                # Paired anew or disconnected on the Dot's page.
                _LOGGER.warning("The Dot refused the link: %s", error)
                self._entry.async_start_reauth(self._hass)
                return
            except (Unreachable, WrongDot) as error:
                if failures == 0:
                    _LOGGER.info("The Dot cannot be reached: %r", error)
                failures += 1
            except (OSError, EOFError, TimeoutError, ValueError, asyncio.LimitOverrunError) as error:
                _LOGGER.info("The link to the Dot ended: %r", error)
                failures = 1
            if failures % LOST == 0:
                await self._search()
            await asyncio.sleep(RETRY[min(failures, len(RETRY)) - 1])

    async def _search(self) -> None:
        data = self._entry.data
        if host := await find(data[CONF_HOST], data[CONF_PORT], data[CONF_PIN]):
            _LOGGER.info("The Dot has moved to %s", host)
            self._hass.config_entries.async_update_entry(
                self._entry, data={**data, CONF_HOST: host}
            )

    async def _serve(self) -> None:
        data = self._entry.data
        connection = await Connection.open(data[CONF_HOST], data[CONF_PORT], data[CONF_PIN])
        stop: list[Callable[[], None]] = []
        try:
            await connection.hello(data[CONF_KEY], self._hass.config.location_name)
            # Reading these takes a moment, so not during the first request.
            await async_get_all_descriptions(self._hass)
            self._session += 1
            self._relist = True
            self._listed = float("-inf")
            self._replies.clear()
            self._changed.clear()
            self._wake.set()
            listen = self._hass.bus.async_listen
            stop = [listen(event, self._registry) for event in REGISTRIES]
            stop.append(listen(EVENT_STATE_CHANGED, self._state))
            stop.append(async_listen_entity_updates(self._hass, ASSISTANT, self._registry))
            self.connected = True
            async with asyncio.TaskGroup() as group:
                group.create_task(self._send(connection))
                group.create_task(self._receive(connection))
        except BaseExceptionGroup as errors:
            raise _first(errors) from None
        finally:
            self.connected = False
            for remove in stop:
                remove()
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
        elif entity_id in self._known or (old is None and home.exposed(self._hass, entity_id)):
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
                lines, self._known = home.everything(self._hass)
            else:
                states = (self._hass.states.get(entity_id) for entity_id in changed)
                lines = [home.update(state) for state in states if state]
                if self._relist:
                    loop.call_at(due, self._wake.set)
            # The changes first, so a result finds them there.
            await connection.send(*lines, *replies)
            # A busy sensor waits, and only its latest value is sent.
            if not replies and lines:
                await self._pause()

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
                    self._hass.async_create_task(self._answer(message, self._session))

    @callback
    def _reply(self, message: dict[str, Any]) -> None:
        self._replies.append(json_dumps(message))
        self._wake.set()

    async def _answer(self, message: dict[str, Any], session: int) -> None:
        try:
            if message["type"] == "actions":
                result = await home.actions(self._hass, message["id"])
            else:
                result = await home.run_all(self._hass, message["steps"])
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
