"""Parse a raw vehicle_status response into the fields the integration shows.

Field paths and charging logic follow live-verified behaviour (AU-market EX5
included).
"""

from __future__ import annotations

from typing import Any

BASIC = ("vehicleStatus", "basicVehicleStatus")
ADD = ("vehicleStatus", "additionalVehicleStatus")
EV = (*ADD, "electricVehicleStatus")
MAINT = (*ADD, "maintenanceStatus")
SAFE = (*ADD, "drivingSafetyStatus")
CLIM = (*ADD, "climateStatus")
RUN = (*ADD, "runningStatus")
TYRES = {"front_left": "Driver", "front_right": "Passenger",
         "rear_left": "DriverRear", "rear_right": "PassengerRear"}
WINDOW_POSITIONS = ("winPosDriver", "winPosPassenger", "winPosDriverRear", "winPosPassengerRear")

CONNECTION_LABELS = {"0": "Disconnected", "1": "Plugged in", "2": "Plugged in", "3": "Charging"}
CHARGING_CODES = ("3",)

DOORS = {
    "driver": ("doorOpenStatusDriver", "doorLockStatusDriver"),
    "passenger": ("doorOpenStatusPassenger", "doorLockStatusPassenger"),
    "driver_rear": ("doorOpenStatusDriverRear", "doorLockStatusDriverRear"),
    "passenger_rear": ("doorOpenStatusPassengerRear", "doorLockStatusPassengerRear"),
}

ARC_MS_PER_DEGREE = 3_600_000.0


def _num(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _int(v: Any) -> int | None:
    n = _num(v)
    return None if n is None else round(n)


def _open(v: Any) -> bool:
    return str(v).lower() in ("1", "true", "open", "opened", "unlocked")


def _locked(v: Any) -> bool:
    return str(v).lower() in ("1", "true", "locked")


def _truthy(v: Any) -> bool:
    return str(v).lower() in ("1", "true", "on", "running", "started")


def _s(v: Any) -> str:
    """Ruby's nil.to_s: None -> ""."""
    return "" if v is None else str(v)


def _coord(v: Any, max_abs: float) -> float | None:
    """Gateways send arc-milliseconds (deg x 3,600,000) or plain degrees."""
    n = _num(v)
    if n is None:
        return None
    if abs(n) > max_abs:
        n /= ARC_MS_PER_DEGREE
    return round(n, 6) if abs(n) <= max_abs else None


class VehicleStatus:
    def __init__(self, response: Any) -> None:
        if isinstance(response, dict):
            data = response.get("data")
            self._data = data if data is not None else response
        else:
            self._data = {}
        if not isinstance(self._data, dict):
            self._data = {}

    @property
    def ok(self) -> bool:
        return bool(self._data)

    def _walk(self, base: tuple[str, ...], *rest: str) -> Any:
        cur: Any = self._data
        for k in (*base, *rest):
            if not isinstance(cur, dict):
                return None
            cur = cur.get(k)
        return cur

    # battery / range
    @property
    def battery_percent(self) -> float | None:
        return _num(self._walk(EV, "chargeLevel"))

    @property
    def range_km(self) -> int | None:
        return _int(self._walk(EV, "distanceToEmptyOnBatteryOnly"))

    # charging
    @property
    def connection_code(self) -> str:
        return _s(self._walk(EV, "statusOfChargerConnection"))

    @property
    def connection_label(self) -> str:
        return CONNECTION_LABELS.get(self.connection_code, "Unknown")

    @property
    def plugged_in(self) -> bool:
        return self.connection_code in ("1", "2", "3")

    @property
    def charging(self) -> bool:
        """The official flag, or the DC contactor closed with clearly negative
        pack current (DC fast charge keeps the flag at 1)."""
        if self.connection_code in CHARGING_CODES:
            return True
        if _s(self._walk(EV, "dcDcConnectStatus")) == "3":
            i = _num(self._walk(EV, "dcChargeIAct"))
            return i is not None and i < -0.5
        return False

    @property
    def time_to_full_min(self) -> int | None:
        if not self.plugged_in:
            return None
        return _int(self._walk(EV, "timeToFullyCharged"))

    @property
    def charge_power_kw(self) -> float | None:
        if not self.charging:
            return 0.0
        if _s(self._walk(EV, "dcDcConnectStatus")) == "3":
            u, i = _num(self._walk(EV, "dcChargeUAct")), _num(self._walk(EV, "dcChargeIAct"))
        else:
            u, i = _num(self._walk(EV, "chargeUAct")), _num(self._walk(EV, "chargeIAct"))
        if u is None or i is None:
            return None
        return round(abs(u * i) / 1000.0, 2)

    # body / vehicle
    @property
    def odometer_km(self) -> float | None:
        return _num(self._walk(MAINT, "odometer"))

    @property
    def aux_battery_percent(self) -> float | None:
        return _num(self._walk(MAINT, "mainBatteryStatus", "chargeLevel"))

    @property
    def aux_battery_voltage(self) -> float | None:
        return _num(self._walk(MAINT, "mainBatteryStatus", "voltage"))

    @property
    def tyre_pressures(self) -> dict[str, float | None]:
        return {
            "front_left": _num(self._walk(MAINT, "tyreStatusDriver")),
            "front_right": _num(self._walk(MAINT, "tyreStatusPassenger")),
            "rear_left": _num(self._walk(MAINT, "tyreStatusDriverRear")),
            "rear_right": _num(self._walk(MAINT, "tyreStatusPassengerRear")),
        }

    @property
    def tyre_temps(self) -> dict[str, float | None]:
        return {pos: _num(self._walk(MAINT, f"tyreTemp{k}")) for pos, k in TYRES.items()}

    def _any_flag(self, prefix: str) -> bool | None:
        vals = [self._walk(MAINT, f"{prefix}{k}") for k in TYRES.values()]
        vals = [_s(v) for v in vals if v is not None and v != ""]
        return None if not vals else any(v not in ("0", "false") for v in vals)

    @property
    def tyre_pressure_warning(self) -> bool | None:
        return self._any_flag("tyrePreWarning")

    @property
    def tyre_temp_warning(self) -> bool | None:
        return self._any_flag("tyreTempWarning")

    # service / trips
    @property
    def days_to_service(self) -> int | None:
        return _int(self._walk(MAINT, "daysToService"))

    @property
    def distance_to_service_km(self) -> int | None:
        return _int(self._walk(MAINT, "distanceToService"))

    @property
    def service_due(self) -> bool | None:
        flag = self._walk(MAINT, "serviceWarningStatus")
        days, dist = self.days_to_service, self.distance_to_service_km
        if flag is None and days is None and dist is None:
            return None
        return (_s(flag) not in ("", "0", "false")
                or (days is not None and days <= 0)
                or (dist is not None and dist <= 0))

    @property
    def avg_consumption(self) -> float | None:
        """kWh/100 km."""
        return _num(self._walk(EV, "averPowerConsumption"))

    @property
    def trip_consumption(self) -> float | None:
        """kWh/100 km over the current trip."""
        return _num(self._walk(EV, "averTraPowerConsumption"))

    @property
    def trip_meter_1(self) -> float | None:
        return _num(self._walk(RUN, "tripMeter1"))

    @property
    def trip_meter_2(self) -> float | None:
        return _num(self._walk(RUN, "tripMeter2"))

    @property
    def avg_speed(self) -> float | None:
        return _num(self._walk(RUN, "avgSpeed"))

    # climate / windows
    @property
    def interior_temp(self) -> float | None:
        return _num(self._walk(CLIM, "interiorTemp"))

    @property
    def exterior_temp(self) -> float | None:
        return _num(self._walk(CLIM, "exteriorTemp"))

    @property
    def ac_on(self) -> bool:
        return _s(self._walk(CLIM, "preClimateActive")) == "true"

    @property
    def defrost_on(self) -> bool:
        return _s(self._walk(CLIM, "defrost")) == "true"

    @property
    def wheel_heat_on(self) -> bool:
        # steerWhlHeatingSts reads 1 while heating, 2 when off (EX5).
        return _s(self._walk(CLIM, "steerWhlHeatingSts")) == "1"

    @property
    def windows_open(self) -> bool:
        return any((_num(self._walk(CLIM, k)) or 0) > 0 for k in WINDOW_POSITIONS)

    @property
    def sunroof_open(self) -> bool | None:
        """sunroofOpenStatus: 1 closed, 2 open. Cars without an opening roof
        send 1 with sunroofOpenStatusValidity false, so that reads unknown."""
        if str(self._walk(CLIM, "sunroofOpenStatusValidity")).lower() in ("false", "0"):
            return None
        status = _s(self._walk(CLIM, "sunroofOpenStatus"))
        pos = _num(self._walk(CLIM, "sunroofPos"))
        if status == "2" or (pos is not None and pos > 0):
            return True
        if status == "1":
            return False
        return None

    @property
    def sunshade_open(self) -> bool | None:
        """curtainOpenStatus: 1 closed, 2 open."""
        status = _s(self._walk(CLIM, "curtainOpenStatus"))
        pos = _num(self._walk(CLIM, "curtainPos"))
        if status == "2" or (pos is not None and pos > 0):
            return True
        return False if status == "1" else None

    @property
    def engine_on(self) -> bool:
        return _truthy(self._walk(BASIC, "engineStatus"))

    @property
    def park_brake(self) -> bool:
        return _truthy(self._walk(SAFE, "electricParkBrakeStatus"))

    @property
    def doors(self) -> dict[str, dict[str, bool]]:
        return {
            name: {"open": _open(self._walk(SAFE, o)), "locked": _locked(self._walk(SAFE, l))}
            for name, (o, l) in DOORS.items()
        }

    @property
    def trunk(self) -> dict[str, bool]:
        return {
            "open": _open(self._walk(SAFE, "trunkOpenStatus")),
            "locked": _locked(self._walk(SAFE, "trunkLockStatus")),
        }

    @property
    def hood_open(self) -> bool:
        return _open(self._walk(SAFE, "engineHoodOpenStatus"))

    @property
    def any_open(self) -> bool:
        return any(d["open"] for d in self.doors.values()) or self.trunk["open"] or self.hood_open

    @property
    def all_locked(self) -> bool:
        return all(d["locked"] for d in self.doors.values()) and self.trunk["locked"]

    # location
    @property
    def position(self) -> dict[str, float | None] | None:
        pos = self._walk(BASIC, "position") or self._walk(("vehicleStatus", "position"))
        if not isinstance(pos, dict):
            return None
        def first(*keys: str) -> Any:
            return next((pos[k] for k in keys if pos.get(k) is not None), None)

        lat = _coord(first("latitude", "lat"), 90)
        lon = _coord(first("longitude", "lng", "lon"), 180)
        if lat is None or lon is None:
            return None
        return {"lat": lat, "lon": lon, "heading": _num(pos.get("heading"))}

    def to_dict(self) -> dict[str, Any]:
        keys = (
            "battery_percent", "range_km", "connection_code", "connection_label",
            "plugged_in", "charging", "time_to_full_min", "charge_power_kw",
            "odometer_km", "aux_battery_percent", "aux_battery_voltage", "tyre_pressures",
            "engine_on", "park_brake", "doors", "trunk", "hood_open", "any_open",
            "all_locked", "position", "interior_temp", "exterior_temp", "ac_on",
            "defrost_on", "wheel_heat_on", "windows_open", "sunroof_open",
            "sunshade_open", "tyre_temps", "tyre_pressure_warning", "tyre_temp_warning",
            "days_to_service", "distance_to_service_km", "service_due", "avg_consumption",
            "trip_consumption", "trip_meter_1", "trip_meter_2", "avg_speed",
        )
        return {k: getattr(self, k) for k in keys}


def parse_charge_schedule(response: Any) -> dict[str, Any] | None:
    """The scheduled-charging window (bizType=6): on/off and HH:MM start/end."""
    data = response.get("data") if isinstance(response, dict) else None
    if not isinstance(data, dict) or not data:
        return None

    def hhmm(v: Any) -> str | None:
        try:
            h, m = str(v).split(":")[:2]
            return f"{int(h):02d}:{int(m):02d}"
        except ValueError:
            return None

    active = any(str(data.get(k)).lower() == "true" for k in ("bcCycleActive", "bcTempActive"))
    return {
        "active": active,
        "repeating": str(data.get("bcCycleActive")).lower() == "true",
        "start": hhmm(data.get("rbcStartTime")),
        "end": hhmm(data.get("rbcEndTime")),
    }
