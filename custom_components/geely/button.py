"""One-shot commands for Geely vehicles."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GeelyConfigEntry
from .entity import GeelyEntity


@dataclass(frozen=True, kw_only=True)
class GeelyButtonDescription(ButtonEntityDescription):
    command: str


BUTTONS: tuple[GeelyButtonDescription, ...] = (
    GeelyButtonDescription(key="flash", name="Horn and lights", icon="mdi:car-light-alert", command="flash"),
    GeelyButtonDescription(key="unlock_boot", name="Unlock boot", icon="mdi:car-back", command="unlock_boot"),
    GeelyButtonDescription(key="windows_close", name="Close windows", icon="mdi:window-closed-variant", command="windows_close"),
    GeelyButtonDescription(key="windows_vent", name="Vent windows", icon="mdi:window-open-variant", command="windows_vent"),
    GeelyButtonDescription(key="windows_open", name="Open windows", icon="mdi:window-open", command="windows_open"),
    GeelyButtonDescription(key="gclean", name="G-Clean", icon="mdi:air-purifier", command="gclean"),
    GeelyButtonDescription(key="refresh", name="Refresh", icon="mdi:refresh", command=""),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: GeelyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(
        GeelyButton(c, d) for c in entry.runtime_data.coordinators.values() for d in BUTTONS
    )


class GeelyButton(GeelyEntity, ButtonEntity):
    entity_description: GeelyButtonDescription

    async def async_press(self) -> None:
        if self.entity_description.command:
            await self.coordinator.async_send(self.entity_description.command)
        else:
            await self.coordinator.async_refresh()
