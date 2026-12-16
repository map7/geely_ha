"""Setting up an entry creates the car's entities without touching the network."""

from unittest.mock import patch

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.geely.const import DOMAIN

from .test_api import STATUS

DATA = {
    "email": "driver@example.com", "country_code": "AU", "idfa": "A", "idfv": "B",
    "token": "tok", "user_id": "42",
    "certs": {"APAC": {"cert_pem": "C", "key_pem": "K", "device_id": "D"}},
    "vehicles": [{"vin": "LTEST000000000001", "region": "APAC", "name": "EX5"}],
}


async def test_setup_and_command(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, unique_id="42")
    entry.add_to_hass(hass)
    with patch("custom_components.geely.api.client.GeelyClient.vehicle_status", return_value=STATUS), \
         patch("custom_components.geely.api.client.GeelyClient.scheduled_charging",
               return_value={"data": {"bcCycleActive": "true", "rbcStartTime": "23:0", "rbcEndTime": "7:0"}}):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert hass.states.get("sensor.ex5_battery").state == "78.0"
    assert hass.states.get("binary_sensor.ex5_charging").state == "on"
    assert hass.states.get("lock.ex5_doors").state == "unlocked"
    tracker = hass.states.get("device_tracker.ex5_location")
    assert tracker.attributes["latitude"] == -38.0

    with patch("custom_components.geely.api.client.GeelyClient.send_command") as send:
        await hass.services.async_call("lock", "lock", {"entity_id": "lock.ex5_doors"}, blocking=True)
    send.assert_called_once_with("lock")

    assert hass.states.get("cover.ex5_sunroof") is not None
    assert hass.states.get("cover.ex5_sunshade") is not None
    assert hass.states.get("binary_sensor.ex5_charge_schedule").state == "on"
    assert hass.states.get("sensor.ex5_charge_schedule_start").state == "23:00"
    assert tracker.attributes["entity_picture"] == "/geely_static/car.jpg"
    with patch("custom_components.geely.api.client.GeelyClient.send_command") as send:
        await hass.services.async_call("cover", "close_cover", {"entity_id": "cover.ex5_sunroof"}, blocking=True)
    send.assert_called_once_with("sunroof_close")

    assert await hass.config_entries.async_unload(entry.entry_id)
