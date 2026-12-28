"""The speaker of a Dot, and the music it plays."""

from datetime import datetime
from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import EchoEntity, add_once_told
from .link import EchoConfigEntry, Link

PARALLEL_UPDATES = 0
VOLUME = MediaPlayerEntityFeature.VOLUME_SET | MediaPlayerEntityFeature.VOLUME_STEP
MUSIC = (
    MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.STOP
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
)
STATES = {"playing": MediaPlayerState.PLAYING, "paused": MediaPlayerState.PAUSED}


async def async_setup_entry(
    hass: HomeAssistant, entry: EchoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    add_once_told(entry, async_add_entities, lambda link: [Speaker(link)])


class Speaker(EchoEntity, MediaPlayerEntity):
    """It carries the name of the Dot itself."""

    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    # As far as one press of a volume key.
    _attr_volume_step = 0.05

    def __init__(self, link: Link) -> None:
        super().__init__(link, "speaker")

    @property
    def _song(self) -> dict[str, Any]:
        """Empty without a player on the Dot, and nearly so without music."""
        return self._told.get("music") or {}

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        return VOLUME | MUSIC if self._song else VOLUME

    @property
    def state(self) -> MediaPlayerState:
        return STATES.get(self._song.get("state"), MediaPlayerState.IDLE)

    @property
    def volume_level(self) -> float | None:
        percent = self._told.get("volume")
        return None if percent is None else percent / 100

    @property
    def media_content_type(self) -> MediaType | None:
        return MediaType.MUSIC if self.media_title else None

    @property
    def media_title(self) -> str | None:
        return self._song.get("title") or None

    @property
    def media_artist(self) -> str | None:
        return self._song.get("by") or None

    @property
    def media_album_name(self) -> str | None:
        return self._song.get("album") or None

    @property
    def media_image_url(self) -> str | None:
        """Home Assistant fetches it and shows it to its users. The address comes from
        the Echo, so it must not lead to something at home that only needs plain HTTP."""
        url = self._song.get("cover") or ""
        return url if url.startswith("https://") else None

    @property
    def media_duration(self) -> int | None:
        return self._song.get("length") or None

    @property
    def media_position(self) -> int | None:
        return self._song.get("at") if self.media_title else None

    @property
    def media_position_updated_at(self) -> datetime | None:
        return self._link.told if self.media_title else None

    async def async_set_volume_level(self, volume: float) -> None:
        await self._link.do("volume", percent=round(volume * 100))

    async def async_media_play(self) -> None:
        await self._link.do("play")

    async def async_media_pause(self) -> None:
        await self._link.do("pause")

    async def async_media_stop(self) -> None:
        await self._link.do("pause")

    async def async_media_next_track(self) -> None:
        await self._link.do("next")

    async def async_media_previous_track(self) -> None:
        await self._link.do("previous")
