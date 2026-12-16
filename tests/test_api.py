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


def _clim(**fields):
    return {"data": {"vehicleStatus": {"additionalVehicleStatus": {"climateStatus": fields}}}}


def test_sunroof_status():
    # Values as reported by a real EX5 with the roof shut.
    assert VehicleStatus(_clim(sunroofPos="0", sunroofOpenStatus="1")).sunroof_open is False
    assert VehicleStatus(_clim(sunroofOpenStatus="2")).sunroof_open is True
    assert VehicleStatus(_clim(sunroofOpenStatus="1", sunroofOpenStatusValidity="false")).sunroof_open is None


def test_sunroof_commands():
    c = commands.build("sunroof_open")
    assert (c.service, c.command, c.params) == ("RWS_2", "start", [{"key": "target", "value": "sunroof"}])
    assert commands.build("sunroof_close").command == "stop"


def test_service_trips_and_tyres():
    from custom_components.geely.api.vehicle_status import ADD
    status = {"data": {"vehicleStatus": {"additionalVehicleStatus": {
        "maintenanceStatus": {"daysToService": "306", "distanceToService": "17636",
                              "serviceWarningStatus": "0", "tyreTempDriver": "26.000",
                              "tyrePreWarningDriver": "0", "tyreTempWarningDriver": "0"},
        "electricVehicleStatus": {"averPowerConsumption": "25.6", "averTraPowerConsumption": "14.9"},
        "runningStatus": {"tripMeter1": "2673.9", "tripMeter2": "87.5", "avgSpeed": "21"},
        "climateStatus": {"curtainPos": "0", "curtainOpenStatus": "1"},
    }}}}
    assert ADD[-1] == "additionalVehicleStatus"
    s = VehicleStatus(status)
    assert (s.days_to_service, s.distance_to_service_km, s.service_due) == (306, 17636, False)
    assert (s.avg_consumption, s.trip_consumption) == (25.6, 14.9)
    assert (s.trip_meter_1, s.trip_meter_2, s.avg_speed) == (2673.9, 87.5, 21)
    assert s.tyre_temps["front_left"] == 26.0
    assert s.tyre_pressure_warning is False and s.tyre_temp_warning is False
    assert s.sunshade_open is False
    assert VehicleStatus({"data": {}}).service_due is None


def test_charge_schedule():
    from custom_components.geely.api.vehicle_status import parse_charge_schedule
    resp = {"code": "1000", "data": {"bcTempActive": "false", "rbcEndTime": "7:0", "bizType": 6,
                                     "bcCycleActive": "false", "rbcStartTime": "23:0"}}
    assert parse_charge_schedule(resp) == {"active": False, "repeating": False,
                                           "start": "23:00", "end": "07:00"}
    assert parse_charge_schedule({"code": "1000", "data": None}) is None
