"""Per-vehicle data coordinator for the Geely integration."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    ApiError,
    AuthError,
    ControlError,
    GeelyClient,
    HttpError,
    VehicleStatus,
)
from .api.vehicle_status import parse_charge_schedule
from .const import DOMAIN, FOLLOW_UP_POLLS, MANUFACTURER

_LOGGER = logging.getLogger(__name__)


class GeelyCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls one vehicle's status and sends its commands."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: GeelyClient,
        vehicle: dict[str, Any],
        interval: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {vehicle['vin']}",
            update_interval=interval,
        )
        self.client = client
        self.vehicle = vehicle
        self.vin: str = vehicle["vin"]
        # Settings held between commands (no status field reports them).
        self.ac_temp: float = 22.0
        self._follow_ups: list = []

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.vin)},
            manufacturer=MANUFACTURER,
            name=self.vehicle.get("name") or f"Geely {self.vin[-6:]}",
            model=self.vehicle.get("series") or self.vehicle.get("model_code"),
            serial_number=self.vin,
        )

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            response = await self.hass.async_add_executor_job(self.client.vehicle_status)
        except AuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except (ApiError, HttpError) as err:
            raise UpdateFailed(f"Could not reach the Geely cloud: {err}") from err

        status = VehicleStatus(response)
        if not status.ok:
            # The telematics unit sleeps; keep the last reading rather than
            # making every entity unavailable.
            if self.data:
                _LOGGER.debug("%s: empty status (car asleep?), keeping last reading", self.vin)
                return self.data
            raise UpdateFailed("The cloud returned no data (the car may be asleep)")

        data = status.to_dict()
        data["captured_at"] = dt_util.utcnow()
        data["charge_schedule"] = await self._async_charge_schedule()
        return data

    async def _async_charge_schedule(self) -> dict[str, Any] | None:
        """Best effort: a failure here should not fail the whole update."""
        try:
            resp = await self.hass.async_add_executor_job(self.client.scheduled_charging)
        except (AuthError, ApiError, HttpError) as err:
            _LOGGER.debug("%s: charge schedule unavailable: %s", self.vin, err)
            return (self.data or {}).get("charge_schedule")
        return parse_charge_schedule(resp)

    async def async_send(self, name: str, **kwargs: Any) -> None:
        """Send a remote command, then re-read the status a few times."""
        try:
            sent = await self.hass.async_add_executor_job(
                lambda: self.client.send_command(name, **kwargs)
            )
        except AuthError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError("Geely login expired; reconfigure the integration") from err
        except ControlError as err:
            raise HomeAssistantError(f"Command refused by the car: {err}") from err
        except (ApiError, HttpError) as err:
            raise HomeAssistantError(f"Could not reach the Geely cloud: {err}") from err

        _LOGGER.info("%s: %s sent", self.vin, sent.label)
        self._schedule_follow_ups()

    @callback
    def _schedule_follow_ups(self) -> None:
        for cancel in self._follow_ups:
            cancel()
        self._follow_ups = [
            async_call_later(self.hass, delay, self._follow_up) for delay in FOLLOW_UP_POLLS
        ]

    async def _follow_up(self, _now: datetime) -> None:
        await self.async_request_refresh()

    @callback
    def async_cancel_follow_ups(self) -> None:
        for cancel in self._follow_ups:
            cancel()
        self._follow_ups = []
