"""Whether a Dot rings, and whether its microphones are on."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import EchoEntity, add_once_told
from .link import EchoConfigEntry, Link

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: EchoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    add_once_told(entry, async_add_entities, lambda link: [Ringing(link), Microphone(link)])


class Ringing(EchoEntity, BinarySensorEntity):
    """A timer, an alarm or a reminder waits for an answer."""

    def __init__(self, link: Link) -> None:
        super().__init__(link, "ringing")

    @property
    def is_on(self) -> bool:
        return self._told.get("ringing") is not None

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        return {"kind": self._told.get("ringing")}


class Microphone(EchoEntity, BinarySensorEntity):
    """Only the button on the Dot can change it, which cuts the microphones off."""

    def __init__(self, link: Link) -> None:
        super().__init__(link, "microphone")

    @property
    def is_on(self) -> bool | None:
        muted = self._told.get("muted")
        return None if muted is None else not muted
