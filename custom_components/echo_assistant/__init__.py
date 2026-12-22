"""Voice control from an Echo Dot that runs our own image."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import CONF_PIN, DOMAIN
from .link import Link

type EchoConfigEntry = ConfigEntry[Link]


async def async_setup_entry(hass: HomeAssistant, entry: EchoConfigEntry) -> bool:
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.data[CONF_PIN])},
        manufacturer="Amazon",
        model="Echo Dot (5th generation)",
        name=entry.title,
    )
    entry.runtime_data = link = Link(hass, entry)
    entry.async_create_background_task(hass, link.run(), f"{DOMAIN} link")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EchoConfigEntry) -> bool:
    """The task ends with the entry."""
    return True
