"""Sunroof and sunshade for Geely vehicles.

State comes from the car's status, so it changes once the car has moved the
roof and the next reading (taken 10 and 40 seconds after a command) shows it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntity,
    CoverEntityDescription,
    CoverEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GeelyConfigEntry
from .entity import GeelyEntity


@dataclass(frozen=True, kw_only=True)
class GeelyCoverDescription(CoverEntityDescription):
    state_key: str
    open_command: str
    close_command: str


COVERS = (
    GeelyCoverDescription(key="sunroof", name="Sunroof", icon="mdi:car-select",
                          device_class=CoverDeviceClass.WINDOW, state_key="sunroof_open",
                          open_command="sunroof_open", close_command="sunroof_close"),
    GeelyCoverDescription(key="sunshade", name="Sunshade", icon="mdi:roller-shade",
                          device_class=CoverDeviceClass.SHADE, state_key="sunshade_open",
                          open_command="sunshade_open", close_command="sunshade_close"),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: GeelyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(
        GeelyCover(c, d) for c in entry.runtime_data.coordinators.values() for d in COVERS
    )


class GeelyCover(GeelyEntity, CoverEntity):
    entity_description: GeelyCoverDescription
    _attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE

    @property
    def is_closed(self) -> bool | None:
        is_open = self.status.get(self.entity_description.state_key)
        return None if is_open is None else not is_open

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self.coordinator.async_send(self.entity_description.open_command)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self.coordinator.async_send(self.entity_description.close_command)
