"""Base entity for Geely vehicles."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import GeelyCoordinator


class GeelyEntity(CoordinatorEntity[GeelyCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: GeelyCoordinator, description: EntityDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.vin}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def status(self) -> dict[str, Any]:
        return self.coordinator.data or {}
