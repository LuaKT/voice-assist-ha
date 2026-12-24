"""How bright the screen of an Echo Show is."""

from homeassistant.components.number import NumberEntity
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import ScreenEntity, add_once_told
from .link import EchoConfigEntry, Link

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: EchoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    add_once_told(entry, async_add_entities, lambda link: [Brightness(link)], part="screen")


class Brightness(ScreenEntity, NumberEntity):
    """Once it is set, the screen no longer follows the light in the room."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 1
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, link: Link) -> None:
        super().__init__(link, "screen_brightness")

    @property
    def native_value(self) -> int | None:
        return self._screen.get("percent")

    async def async_set_native_value(self, value: float) -> None:
        await self._link.do("brightness", percent=round(value))
