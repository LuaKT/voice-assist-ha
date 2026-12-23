"""What happens at a Dot, for automations."""

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import EchoEntity, add_once_told
from .link import EchoConfigEntry, Link

PARALLEL_UPDATES = 0
EVENTS = {
    # With several Dots in a home, one answers and the others say so.
    "wake_word": ["answered", "answered_elsewhere"],
    "button": ["action", "volume_up", "volume_down"],
}


async def async_setup_entry(
    hass: HomeAssistant, entry: EchoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    add_once_told(entry, async_add_entities, lambda link: [Happening(link, key) for key in EVENTS])


class Happening(EchoEntity, EventEntity):
    def __init__(self, link: Link, key: str) -> None:
        super().__init__(link, key)
        self._key = key
        self._attr_event_types = EVENTS[key]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self._link.happened, self._happened)
        )

    @callback
    def _happened(self, name: str, what: str) -> None:
        # Newer software on the Dot may know more of them.
        if name == self._key and what in self.event_types:
            self._trigger_event(what)
            self.async_write_ha_state()
