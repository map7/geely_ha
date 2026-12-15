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
            "defrost_on", "wheel_heat_on", "windows_open",
        )
        return {k: getattr(self, k) for k in keys}
