"""Binary sensors for Geely vehicles."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GeelyConfigEntry
from .entity import GeelyEntity


@dataclass(frozen=True, kw_only=True)
class GeelyBinaryDescription(BinarySensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], bool | None]


def _door(name: str) -> Callable[[dict[str, Any]], bool | None]:
    return lambda s: ((s.get("doors") or {}).get(name) or {}).get("open")


DOOR_NAMES = {
    "driver": "Driver door",
    "passenger": "Passenger door",
    "driver_rear": "Rear left door",
    "passenger_rear": "Rear right door",
}

BINARY_SENSORS: tuple[GeelyBinaryDescription, ...] = (
    GeelyBinaryDescription(
        key="plugged_in", name="Plugged in", device_class=BinarySensorDeviceClass.PLUG,
        value_fn=lambda s: s.get("plugged_in"),
    ),
    GeelyBinaryDescription(
        key="charging", name="Charging", device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        value_fn=lambda s: s.get("charging"),
    ),
    *(
        GeelyBinaryDescription(
            key=f"door_{key}", name=name, device_class=BinarySensorDeviceClass.DOOR,
            value_fn=_door(key),
        )
        for key, name in DOOR_NAMES.items()
    ),
    GeelyBinaryDescription(
        key="trunk", name="Boot", device_class=BinarySensorDeviceClass.OPENING,
        icon="mdi:car-back", value_fn=lambda s: (s.get("trunk") or {}).get("open"),
    ),
    GeelyBinaryDescription(
        key="hood", name="Bonnet", device_class=BinarySensorDeviceClass.OPENING,
        value_fn=lambda s: s.get("hood_open"),
    ),
    GeelyBinaryDescription(
        key="any_open", name="Anything open", device_class=BinarySensorDeviceClass.OPENING,
        value_fn=lambda s: s.get("any_open"),
    ),
    GeelyBinaryDescription(
        key="windows", name="Windows", device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda s: s.get("windows_open"),
    ),
    GeelyBinaryDescription(
        key="ignition", name="Ignition", device_class=BinarySensorDeviceClass.POWER,
        icon="mdi:car-key", value_fn=lambda s: s.get("engine_on"),
    ),
    GeelyBinaryDescription(
        key="service_due", name="Service due", device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda s: s.get("service_due"),
    ),
    GeelyBinaryDescription(
        key="tyre_pressure_warning", name="Tyre pressure warning",
        device_class=BinarySensorDeviceClass.PROBLEM, value_fn=lambda s: s.get("tyre_pressure_warning"),
    ),
    GeelyBinaryDescription(
        key="tyre_temp_warning", name="Tyre temperature warning",
        device_class=BinarySensorDeviceClass.PROBLEM, value_fn=lambda s: s.get("tyre_temp_warning"),
    ),
    GeelyBinaryDescription(
        key="charge_schedule", name="Charge schedule", icon="mdi:calendar-clock",
        value_fn=lambda s: (s.get("charge_schedule") or {}).get("active"),
    ),
    GeelyBinaryDescription(
        key="park_brake", name="Park brake", icon="mdi:car-brake-parking",
        value_fn=lambda s: s.get("park_brake"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: GeelyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(
        GeelyBinarySensor(c, d)
        for c in entry.runtime_data.coordinators.values()
        for d in BINARY_SENSORS
    )


class GeelyBinarySensor(GeelyEntity, BinarySensorEntity):
    entity_description: GeelyBinaryDescription

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.status)
