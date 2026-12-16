"""Sensors for Geely vehicles."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfEnergyDistance,
    UnitOfLength,
    UnitOfPower,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GeelyConfigEntry
from .api.vehicle_status import CONNECTION_LABELS
from .entity import GeelyEntity


def _charge_finish(s: dict[str, Any]) -> datetime | None:
    minutes = s.get("time_to_full_min")
    if not s.get("charging") or not minutes or minutes <= 0 or not s.get("captured_at"):
        return None
    return s["captured_at"] + timedelta(minutes=minutes)


def _tyre(pos: str) -> Callable[[dict[str, Any]], Any]:
    return lambda s: (s.get("tyre_pressures") or {}).get(pos)


def _tyre_temp(pos: str) -> Callable[[dict[str, Any]], Any]:
    return lambda s: (s.get("tyre_temps") or {}).get(pos)


def _schedule(key: str) -> Callable[[dict[str, Any]], Any]:
    return lambda s: (s.get("charge_schedule") or {}).get(key)


@dataclass(frozen=True, kw_only=True)
class GeelySensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]


SENSORS: tuple[GeelySensorDescription, ...] = (
    GeelySensorDescription(
        key="battery", name="Battery", device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.get("battery_percent"),
    ),
    GeelySensorDescription(
        key="range", name="Range", device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS, state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:map-marker-distance", value_fn=lambda s: s.get("range_km"),
    ),
    GeelySensorDescription(
        key="charger_connection", name="Charger", device_class=SensorDeviceClass.ENUM,
        options=sorted({*CONNECTION_LABELS.values(), "Unknown"}), icon="mdi:ev-plug-type2",
        value_fn=lambda s: s.get("connection_label"),
    ),
    GeelySensorDescription(
        key="time_to_full", name="Time to full", device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES, icon="mdi:timer-outline",
        value_fn=lambda s: s.get("time_to_full_min"),
    ),
    GeelySensorDescription(
        key="charge_finish", name="Charge finish", device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_charge_finish,
    ),
    GeelySensorDescription(
        key="charge_power", name="Charge power", device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT, state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.get("charge_power_kw"),
    ),
    GeelySensorDescription(
        key="odometer", name="Odometer", device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS, state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:counter", value_fn=lambda s: s.get("odometer_km"),
    ),
    GeelySensorDescription(
        key="aux_battery", name="12V battery", device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC, value_fn=lambda s: s.get("aux_battery_percent"),
    ),
    GeelySensorDescription(
        key="aux_battery_voltage", name="12V battery voltage", device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT, state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC, value_fn=lambda s: s.get("aux_battery_voltage"),
    ),
    *(
        GeelySensorDescription(
            key=f"tyre_{pos}", name=f"Tyre {pos.replace('_', ' ')}",
            device_class=SensorDeviceClass.PRESSURE, native_unit_of_measurement=UnitOfPressure.KPA,
            state_class=SensorStateClass.MEASUREMENT, icon="mdi:car-tire-alert",
            suggested_display_precision=0,
            value_fn=_tyre(pos),
        )
        for pos in ("front_left", "front_right", "rear_left", "rear_right")
    ),
    *(
        GeelySensorDescription(
            key=f"tyre_temp_{pos}", name=f"Tyre temperature {pos.replace('_', ' ')}",
            device_class=SensorDeviceClass.TEMPERATURE,
            native_unit_of_measurement=UnitOfTemperature.CELSIUS,
            state_class=SensorStateClass.MEASUREMENT, entity_category=EntityCategory.DIAGNOSTIC,
            value_fn=_tyre_temp(pos),
        )
        for pos in ("front_left", "front_right", "rear_left", "rear_right")
    ),
    GeelySensorDescription(
        key="days_to_service", name="Service due in", device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS, icon="mdi:wrench-clock",
        value_fn=lambda s: s.get("days_to_service"),
    ),
    GeelySensorDescription(
        key="distance_to_service", name="Service due in distance",
        device_class=SensorDeviceClass.DISTANCE, native_unit_of_measurement=UnitOfLength.KILOMETERS,
        icon="mdi:wrench-clock", value_fn=lambda s: s.get("distance_to_service_km"),
    ),
    GeelySensorDescription(
        key="avg_consumption", name="Average consumption",
        device_class=SensorDeviceClass.ENERGY_DISTANCE,
        native_unit_of_measurement=UnitOfEnergyDistance.KILO_WATT_HOUR_PER_100_KM,
        state_class=SensorStateClass.MEASUREMENT, value_fn=lambda s: s.get("avg_consumption"),
    ),
    GeelySensorDescription(
        key="trip_consumption", name="Trip consumption",
        device_class=SensorDeviceClass.ENERGY_DISTANCE,
        native_unit_of_measurement=UnitOfEnergyDistance.KILO_WATT_HOUR_PER_100_KM,
        state_class=SensorStateClass.MEASUREMENT, value_fn=lambda s: s.get("trip_consumption"),
    ),
    GeelySensorDescription(
        key="trip_meter_1", name="Trip A", device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS, icon="mdi:map-marker-path",
        value_fn=lambda s: s.get("trip_meter_1"),
    ),
    GeelySensorDescription(
        key="trip_meter_2", name="Trip B", device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS, icon="mdi:map-marker-path",
        value_fn=lambda s: s.get("trip_meter_2"),
    ),
    GeelySensorDescription(
        key="avg_speed", name="Average speed", device_class=SensorDeviceClass.SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        value_fn=lambda s: s.get("avg_speed"),
    ),
    GeelySensorDescription(
        key="charge_schedule_start", name="Charge schedule start", icon="mdi:clock-start",
        value_fn=_schedule("start"),
    ),
    GeelySensorDescription(
        key="charge_schedule_end", name="Charge schedule end", icon="mdi:clock-end",
        value_fn=_schedule("end"),
    ),
    GeelySensorDescription(
        key="interior_temp", name="Interior temperature", device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS, state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.get("interior_temp"),
    ),
    GeelySensorDescription(
        key="exterior_temp", name="Exterior temperature", device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS, state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.get("exterior_temp"),
    ),
    GeelySensorDescription(
        key="last_update", name="Last update", device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC, value_fn=lambda s: s.get("captured_at"),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: GeelyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(
        GeelySensor(c, d) for c in entry.runtime_data.coordinators.values() for d in SENSORS
    )


class GeelySensor(GeelyEntity, SensorEntity):
    entity_description: GeelySensorDescription

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.status)
