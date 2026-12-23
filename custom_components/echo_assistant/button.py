"""What a Dot can be asked to do."""

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import EchoEntity, add_once_told
from .link import EchoConfigEntry, Link

PARALLEL_UPDATES = 0
# The Dot knows them by the same names.
BUTTONS = (
    ButtonEntityDescription(key="stop_ringing"),
    ButtonEntityDescription(
        key="identify",
        device_class=ButtonDeviceClass.IDENTIFY,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: EchoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    add_once_told(entry, async_add_entities, lambda link: [EchoButton(link, d) for d in BUTTONS])


class EchoButton(EchoEntity, ButtonEntity):
    def __init__(self, link: Link, description: ButtonEntityDescription) -> None:
        super().__init__(link, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        await self._link.do(self.entity_description.key)
