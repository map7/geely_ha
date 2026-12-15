"""Seat heating level. The car does not report seat heat, so the state shown
is the last level sent from Home Assistant."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import GeelyConfigEntry
from .entity import GeelyEntity

OPTIONS = ["off", "1", "2", "3"]

SEATS = {
    "driver": SelectEntityDescription(
        key="seat_heat_driver", name="Driver seat heat", icon="mdi:car-seat-heater", options=OPTIONS
    ),
    "passenger": SelectEntityDescription(
        key="seat_heat_passenger", name="Passenger seat heat", icon="mdi:car-seat-heater", options=OPTIONS
    ),
}


async def async_setup_entry(
    hass: HomeAssistant, entry: GeelyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(
        GeelySeatHeat(c, seat, d)
        for c in entry.runtime_data.coordinators.values()
        for seat, d in SEATS.items()
    )


class GeelySeatHeat(GeelyEntity, SelectEntity, RestoreEntity):
    _attr_assumed_state = True

    def __init__(self, coordinator, seat: str, description: SelectEntityDescription) -> None:
        super().__init__(coordinator, description)
        self._seat = seat
        self._attr_current_option = "off"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last and last.state in OPTIONS:
            self._attr_current_option = last.state

    async def async_select_option(self, option: str) -> None:
        if option == "off":
            await self.coordinator.async_send(f"seat_heat_{self._seat}_off")
        else:
            await self.coordinator.async_send(f"seat_heat_{self._seat}_on", level=option)
        self._attr_current_option = option
        self.async_write_ha_state()
