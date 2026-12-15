"""Door lock for Geely vehicles."""

from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import GeelyConfigEntry
from .entity import GeelyEntity

DOORS = EntityDescription(key="doors_lock", name="Doors")


async def async_setup_entry(
    hass: HomeAssistant, entry: GeelyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities(GeelyLock(c, DOORS) for c in entry.runtime_data.coordinators.values())


class GeelyLock(GeelyEntity, LockEntity):
    """All doors and the boot. Locked only when every one reports locked."""

    @property
    def is_locked(self) -> bool | None:
        return self.status.get("all_locked")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        doors = self.status.get("doors") or {}
        attrs = {f"{k}_locked": v.get("locked") for k, v in doors.items()}
        attrs["boot_locked"] = (self.status.get("trunk") or {}).get("locked")
        return attrs

    async def async_lock(self, **kwargs: Any) -> None:
        await self.coordinator.async_send("lock")

    async def async_unlock(self, **kwargs: Any) -> None:
        await self.coordinator.async_send("unlock")
