"""Pure protocol tests (no network)."""

from custom_components.geely.api import commands
from custom_components.geely.api.signer import DEFAULT_ACCEPT, Signer
from custom_components.geely.api.vehicle_status import VehicleStatus

STATUS = {"code": "1000", "data": {"vehicleStatus": {
    "basicVehicleStatus": {"position": {"latitude": "-136800000", "longitude": "520560000"}},
    "additionalVehicleStatus": {
        "electricVehicleStatus": {"chargeLevel": "78", "statusOfChargerConnection": "1",
                                  "dcDcConnectStatus": "3", "dcChargeIAct": "-120.5",
                                  "dcChargeUAct": "400", "timeToFullyCharged": "35"},
        "drivingSafetyStatus": {"doorLockStatusDriver": "1", "doorOpenStatusPassenger": "1"},
    }}}}


def test_signature_matches_reference():
    # Reference value produced by the original Ruby implementation.
    s = Signer("X", "5b2e7f2f569e4173a9aea65e0c9133e3")
    sig = s.sign(method="GET",
                 url="https://apis.ecloudkr.com/remote-control/vehicle/status/VIN1?userId=12&latest=&target=",
                 body="", accept=DEFAULT_ACCEPT, nonce="abc-123", ts_ms=1700000000000)
    assert sig == "xrwq0vxgOq6nngRMGIPUux7IqQQ="


def test_status_parsing():
    s = VehicleStatus(STATUS)
    assert s.battery_percent == 78
    assert s.plugged_in and s.charging  # DC contactor closed with negative current
    assert s.charge_power_kw == 48.2
    assert s.time_to_full_min == 35
    assert s.position == {"lat": -38.0, "lon": 144.6, "heading": None}
    assert s.any_open and not s.all_locked


def test_empty_status():
    assert not VehicleStatus({"code": "1000", "data": {}}).ok


def test_commands_clamp():
    assert commands.build("ac_on", temp=99).params[1]["value"] == "22.0"
    assert commands.build("ac_on", temp=24.5).params[1]["value"] == "24.5"
    assert commands.build("seat_heat_driver_on", level="9").params[0]["value"] == "2"
