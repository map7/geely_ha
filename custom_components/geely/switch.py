"""Switches for Geely vehicles: climate and charging.

State comes from the car's status, so it changes only once the car has acted
and the next reading (taken automatically 10 and 40 seconds after a command)
shows it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GeelyConfigEntry
from .coordinator import GeelyCoordinator
from .entity import GeelyEntity


@dataclass(frozen=True, kw_only=True)
class GeelySwitchDescription(SwitchEntityDescription):
    value_fn: Callable[[dict[str, Any]], bool | None]
    on_command: str
    off_command: str
    # Extra command arguments taken from coordinator settings.
    args_fn: Callable[[GeelyCoordinator], dict[str, Any]] = lambda _c: {}


SWITCHES: tuple[GeelySwitchDescription, ...] = (
    GeelySwitchDescription(
        key="climate", name="Air conditioning", icon="mdi:air-conditioner",
        value_fn=lambda s: s.get("ac_on"), on_command="ac_on", off_command="ac_off",
        args_fn=lambda c: {"temp": c.ac_temp},
    ),
    GeelySwitchDescription(
        key="defrost", name="Defrost", icon="mdi:car-defrost-front",
        value_fn=lambda s: s.get("defrost_on"), on_command="defrost_on", off_command="defrost_off",
    ),
    GeelySwitchDescription(
        key="wheel_heat", name="Steering wheel heat", icon="mdi:steering",
        value_fn=lambda s: s.get("wheel_heat_on"),
        on_command="wheel_heat_on", off_command="wheel_heat_off",
    ),
    GeelySwitchDescription(
        key="charging_switch", name="Charging", icon="mdi:ev-station",
        value_fn=lambda s: s.get("charging"), on_command="charge_start", off_command="charge_stop",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: GeelyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(
        GeelySwitch(c, d) for c in entry.runtime_data.coordinators.values() for d in SWITCHES
    )


class GeelySwitch(GeelyEntity, SwitchEntity):
    entity_description: GeelySwitchDescription

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.status)

    async def async_turn_on(self, **kwargs: Any) -> None:
        d = self.entity_description
        await self.coordinator.async_send(d.on_command, **d.args_fn(self.coordinator))

    async def async_turn_off(self, **kwargs: Any) -> None:
        d = self.entity_description
        await self.coordinator.async_send(d.off_command, **d.args_fn(self.coordinator))
