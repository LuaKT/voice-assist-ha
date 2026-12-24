"""Voice control from an Echo that runs our own software."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .link import EchoConfigEntry, Link, register

PLATFORMS = (
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.MEDIA_PLAYER,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
)


async def async_setup_entry(hass: HomeAssistant, entry: EchoConfigEntry) -> bool:
    register(hass, entry)
    entry.runtime_data = link = Link(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(hass, link.run(), f"{DOMAIN} link")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EchoConfigEntry) -> bool:
    """The link's task ends with the entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
