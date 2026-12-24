"""The screen of an Echo Show, and whether it follows the light in the room."""

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ScreenEntity, add_once_told
from .link import EchoConfigEntry, Link

PARALLEL_UPDATES = 0
# Not a light, or "turn off the lights" would turn off the screen as well.
SCREEN = SwitchEntityDescription(key="screen")
ADAPTS = SwitchEntityDescription(key="adaptive_brightness", entity_category=EntityCategory.CONFIG)


async def async_setup_entry(
    hass: HomeAssistant, entry: EchoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    add_once_told(
        entry,
        async_add_entities,
        lambda link: [
            ScreenSwitch(link, SCREEN, shows="on", does="screen"),
            ScreenSwitch(link, ADAPTS, shows="adapts", does="adapt"),
        ],
        part="screen",
    )


class ScreenSwitch(ScreenEntity, SwitchEntity):
    def __init__(
        self, link: Link, description: SwitchEntityDescription, *, shows: str, does: str
    ) -> None:
        super().__init__(link, description.key)
        self.entity_description = description
        self._shows, self._does = shows, does

    @property
    def is_on(self) -> bool | None:
        return self._screen.get(self._shows)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._link.do(self._does, on=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._link.do(self._does, on=False)
