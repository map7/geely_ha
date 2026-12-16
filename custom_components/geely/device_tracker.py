"""Location of Geely vehicles."""

from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GeelyConfigEntry
from .const import CAR_PICTURE_URL
from .entity import GeelyEntity

LOCATION = EntityDescription(key="location", name="Location", icon="mdi:car")


async def async_setup_entry(
    hass: HomeAssistant, entry: GeelyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(
        GeelyTracker(c, LOCATION) for c in entry.runtime_data.coordinators.values()
    )


class GeelyTracker(GeelyEntity, TrackerEntity):
    _attr_source_type = SourceType.GPS
    _attr_entity_picture = CAR_PICTURE_URL

    @property
    def _pos(self) -> dict[str, Any]:
        return self.status.get("position") or {}

    @property
    def latitude(self) -> float | None:
        return self._pos.get("lat")

    @property
    def longitude(self) -> float | None:
        return self._pos.get("lon")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        heading = self._pos.get("heading")
        return {"heading": heading} if heading is not None else {}
