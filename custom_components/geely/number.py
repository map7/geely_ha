"""AC target temperature, used by the Air conditioning switch."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntityDescription,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GeelyConfigEntry
from .api.commands import DEFAULT_TEMP
from .entity import GeelyEntity

AC_TEMP = NumberEntityDescription(
    key="ac_temperature", name="AC temperature", device_class=NumberDeviceClass.TEMPERATURE,
    native_unit_of_measurement=UnitOfTemperature.CELSIUS, native_min_value=15.5,
    native_max_value=28.5, native_step=0.5, mode=NumberMode.SLIDER,
    entity_category=EntityCategory.CONFIG, icon="mdi:thermometer",
)


async def async_setup_entry(
    hass: HomeAssistant, entry: GeelyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(GeelyAcTemp(c, AC_TEMP) for c in entry.runtime_data.coordinators.values())


class GeelyAcTemp(GeelyEntity, RestoreNumber):
    """A setting kept in Home Assistant; nothing is sent until AC is turned on."""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last and last.native_value is not None:
            self.coordinator.ac_temp = last.native_value
        else:
            self.coordinator.ac_temp = float(DEFAULT_TEMP)

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> float:
        return self.coordinator.ac_temp

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.ac_temp = value
        self.async_write_ha_state()
