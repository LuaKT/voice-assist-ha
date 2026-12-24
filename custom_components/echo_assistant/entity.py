"""What all entities of an Echo have in common."""

from collections.abc import Callable, Iterable
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_PIN, DOMAIN
from .link import EchoConfigEntry, Link


class EchoEntity(Entity):
    """Shows some of what the Dot tells about itself."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, link: Link, key: str) -> None:
        self._link = link
        pin = link.entry.data[CONF_PIN]
        self._attr_translation_key = key
        self._attr_unique_id = f"{pin}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, pin)})

    @property
    def available(self) -> bool:
        return self._link.state is not None

    @property
    def _told(self) -> dict[str, Any]:
        return self._link.state or {}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self._link.signal, self.async_write_ha_state)
        )


class ScreenEntity(EchoEntity):
    """Unavailable while nothing is drawn on the screen."""

    @property
    def available(self) -> bool:
        return bool(self._screen)

    @property
    def _screen(self) -> dict[str, Any]:
        return self._told.get("screen") or {}


@callback
def add_once_told(
    entry: EchoConfigEntry,
    add: AddConfigEntryEntitiesCallback,
    make: Callable[[Link], Iterable[EchoEntity]],
    part: str | None = None,
) -> None:
    """A Dot with older software tells nothing about itself, and gets no entities.
    `part` is something that not every Echo has."""
    link = entry.runtime_data
    done = False

    @callback
    def told() -> None:
        nonlocal done
        if not done and link.state is not None and (part is None or link.state.get(part)):
            done = True
            add(make(link))

    entry.async_on_unload(async_dispatcher_connect(link.hass, link.signal, told))
    told()
