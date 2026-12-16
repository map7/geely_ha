"""The Geely integration: battery, charging, status and remote commands for
Geely EVs via the Geely Overseas cloud."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.event import async_track_time_interval

from .api import ApiError, AuthError, GeelyClient, HttpError
from .const import (
    CAR_PICTURE_URL,
    CONF_CERTS,
    CONF_SCAN_MINUTES,
    CONF_TOKEN,
    CONF_USER_ID,
    CONF_VEHICLES,
    DEFAULT_SCAN_MINUTES,
    HEARTBEAT_INTERVAL,
)
from .coordinator import GeelyCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.COVER,
    Platform.DEVICE_TRACKER,
    Platform.LOCK,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


@dataclass
class GeelyRuntimeData:
    coordinators: dict[str, GeelyCoordinator] = field(default_factory=dict)


type GeelyConfigEntry = ConfigEntry[GeelyRuntimeData]


def build_client(entry: ConfigEntry, vehicle: dict) -> GeelyClient:
    data = entry.data
    cert = data[CONF_CERTS][vehicle["region"]]
    return GeelyClient(
        region=vehicle["region"],
        cidpsso_token=data[CONF_TOKEN],
        user_id=data[CONF_USER_ID],
        email=data[CONF_EMAIL],
        vin=vehicle["vin"],
        cert_pem=cert["cert_pem"],
        key_pem=cert["key_pem"],
        device_id=cert.get("device_id"),
        vehicle_series=vehicle.get("series"),
        vehicle_model=vehicle.get("model_code"),
    )


async def _async_register_static(hass: HomeAssistant) -> None:
    """Serve the small car picture used as the location marker (once)."""
    if hass.data.get(CAR_PICTURE_URL):
        return
    hass.data[CAR_PICTURE_URL] = True
    path = Path(__file__).parent / "static" / "car.jpg"
    await hass.http.async_register_static_paths([StaticPathConfig(CAR_PICTURE_URL, str(path), True)])


async def async_setup_entry(hass: HomeAssistant, entry: GeelyConfigEntry) -> bool:
    await _async_register_static(hass)
    interval = timedelta(minutes=entry.options.get(CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES))
    runtime = GeelyRuntimeData()
    for vehicle in entry.data[CONF_VEHICLES]:
        coordinator = GeelyCoordinator(hass, entry, build_client(entry, vehicle), vehicle, interval)
        runtime.coordinators[vehicle["vin"]] = coordinator

    for coordinator in runtime.coordinators.values():
        await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = runtime
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _heartbeat(_now: datetime) -> None:
        """Use the login token without waking the car, so a revoked login
        is noticed even between polls."""
        coordinator = next(iter(runtime.coordinators.values()), None)
        if coordinator is None:
            return
        try:
            await hass.async_add_executor_job(coordinator.client.check_login)
        except AuthError:
            _LOGGER.warning("Geely login revoked; reauthentication required")
            entry.async_start_reauth(hass)
        except (ApiError, HttpError) as err:
            # Network trouble says nothing about the login; retry next beat.
            _LOGGER.debug("Heartbeat failed: %s", err)

    entry.async_on_unload(async_track_time_interval(hass, _heartbeat, HEARTBEAT_INTERVAL))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    for coordinator in runtime.coordinators.values():
        entry.async_on_unload(coordinator.async_cancel_follow_ups)
    return True


async def _async_reload(hass: HomeAssistant, entry: GeelyConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GeelyConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
