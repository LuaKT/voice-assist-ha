"""What comes next on an Echo, what it is doing, and how light it is there."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import LIGHT_LUX, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .entity import EchoEntity, ScreenEntity, add_once_told
from .link import EchoConfigEntry, Link

PARALLEL_UPDATES = 0


def _part(of: str, name: str) -> Callable[[dict[str, Any]], Any]:
    """Unknown while there is no timer or alarm."""
    return lambda told: (told.get(of) or {}).get(name)


def _time(of: str, name: str) -> Callable[[dict[str, Any]], datetime | None]:
    part = _part(of, name)

    def read(told: dict[str, Any]) -> datetime | None:
        at = part(told)
        return None if at is None else datetime.fromtimestamp(at, UTC)

    return read


@dataclass(frozen=True, kw_only=True)
class Description(SensorEntityDescription):
    read: Callable[[dict[str, Any]], StateType | datetime]


SENSORS = (
    Description(
        key="activity",
        device_class=SensorDeviceClass.ENUM,
        options=["idle", "listening", "thinking", "speaking"],
        read=lambda told: told.get("activity"),
    ),
    Description(
        key="next_timer", device_class=SensorDeviceClass.TIMESTAMP, read=_time("timer", "ends")
    ),
    Description(key="next_timer_name", read=_part("timer", "name")),
    Description(
        key="next_timer_length",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        # Shown as “25m” rather than “1,500.00 s”.
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        read=_part("timer", "length"),
    ),
    Description(
        key="next_alarm", device_class=SensorDeviceClass.TIMESTAMP, read=_time("alarm", "at")
    ),
    Description(key="next_alarm_name", read=_part("alarm", "name")),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: EchoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    add_once_told(entry, async_add_entities, lambda link: [EchoSensor(link, d) for d in SENSORS])
    add_once_told(entry, async_add_entities, lambda link: [Illuminance(link)], part="screen")


class EchoSensor(EchoEntity, SensorEntity):
    entity_description: Description

    def __init__(self, link: Link, description: Description) -> None:
        super().__init__(link, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        return self.entity_description.read(self._told)


class Illuminance(ScreenEntity, SensorEntity):
    """What the screen sets its brightness by."""

    _attr_device_class = SensorDeviceClass.ILLUMINANCE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = LIGHT_LUX

    def __init__(self, link: Link) -> None:
        super().__init__(link, "illuminance")

    @property
    def native_value(self) -> int | None:
        return self._screen.get("lux")
