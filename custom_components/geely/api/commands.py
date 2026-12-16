"""The remote commands this integration can send, as fixed recipes.

Every recipe is the shape the official app sends to
PUT /remote-control/vehicle/telematics/{vin}, as recorded by the MIT-licensed
YossiKon/geely-connect integration (verified on EX5-family cars). Commands
nobody has verified, such as a powered boot open, are deliberately left out.
"""

from __future__ import annotations

from dataclasses import dataclass, field

DOOR_ALL = [{"key": "door", "value": "all"}]
TEMPS = [f"{15.5 + i * 0.5:.1f}" for i in range(27)]  # 15.5 .. 28.5
DEFAULT_TEMP = "22.0"
SEAT_LEVELS = ["1", "2", "3"]
SEATS = {"driver": "front-left", "passenger": "front-right"}


@dataclass(frozen=True)
class Command:
    name: str
    label: str
    service: str
    command: str
    params: list[dict[str, str]] = field(default_factory=list)
    duration: int = 0


def _temp(value: object) -> str:
    try:
        t = f"{float(value):.1f}"  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return DEFAULT_TEMP
    return t if t in TEMPS else DEFAULT_TEMP


def build(name: str, *, temp: object = None, level: object = None) -> Command:
    """Build the command called ``name``. Raises KeyError for unknown names."""
    t = _temp(temp)
    lvl = str(level) if str(level) in SEAT_LEVELS else "2"

    def c(label: str, service: str, command: str, params: list, duration: int = 0) -> Command:
        return Command(name, label, service, command, params, duration)

    match name:
        # security
        case "lock":
            return c("Lock doors", "RDL_2", "start", DOOR_ALL)
        case "unlock":
            return c("Unlock doors", "RDU_2", "start", DOOR_ALL)
        case "unlock_boot":
            return c("Unlock boot", "RDU_2", "start", [{"key": "target", "value": "trunk"}])
        case "flash":
            return c("Horn and lights", "RHL", "start", [{"key": "rhl", "value": "horn-light-flash"}])
        # climate
        case "ac_on":
            return c(f"AC on at {t}", "RCE_2", "start",
                     [{"key": "rce.conditioner", "value": "1"}, {"key": "rce.temp", "value": t}], 180)
        case "ac_off":
            return c("AC off", "RCE_2", "stop",
                     [{"key": "rce.conditioner", "value": "1"}, {"key": "rce.temp", "value": t}])
        case "defrost_on":
            return c("Defrost on", "RCE_2", "start",
                     [{"key": "rce.conditioner", "value": "2"}, {"key": "rce.level", "value": "2"}], 90)
        case "defrost_off":
            return c("Defrost off", "RCE_2", "stop",
                     [{"key": "rce.conditioner", "value": "2"}, {"key": "rce.level", "value": "2"}])
        case "wheel_heat_on":
            return c("Steering wheel heat on", "RCE_2", "start",
                     [{"key": "rce.heat", "value": "steering_wheel"}], 48)
        case "wheel_heat_off":
            return c("Steering wheel heat off", "RCE_2", "stop",
                     [{"key": "rce.heat", "value": "steering_wheel"}])
        case "seat_heat_driver_on" | "seat_heat_passenger_on":
            seat = name.split("_")[2]
            return c(f"{seat.capitalize()} seat heat {lvl}", "RCE_2", "start",
                     [{"key": "rce.level", "value": lvl}, {"key": "rce.heat", "value": SEATS[seat]}], 90)
        case "seat_heat_driver_off" | "seat_heat_passenger_off":
            seat = name.split("_")[2]
            return c(f"{seat.capitalize()} seat heat off", "RCE_2", "stop",
                     [{"key": "rce.level", "value": "0"}, {"key": "rce.heat", "value": SEATS[seat]}])
        case "gclean":
            return c("G-Clean", "RCC_2", "start", [{"key": "rcc.ventilation", "value": "cabin"}], 6)
        # windows
        case "windows_close":
            return c("Close windows", "RWS_2", "stop", [{"key": "target", "value": "window"}])
        case "windows_vent":
            return c("Vent windows", "RWS_2", "start", [{"key": "target", "value": "ventilate"}])
        case "windows_open":
            return c("Open windows", "RWS_2", "start", [{"key": "target", "value": "window"}])
        case "sunroof_open":
            return c("Open sunroof", "RWS_2", "start", [{"key": "target", "value": "sunroof"}])
        case "sunroof_close":
            return c("Close sunroof", "RWS_2", "stop", [{"key": "target", "value": "sunroof"}])
        case "sunshade_open":
            return c("Open sunshade", "RWS_2", "start", [{"key": "target", "value": "sunshade"}])
        case "sunshade_close":
            return c("Close sunshade", "RWS_2", "stop", [{"key": "target", "value": "sunshade"}])
        # charging
        case "charge_start":
            return c("Start charging", "RCS", "start",
                     [{"key": "operation", "value": "1"}, {"key": "rcs.restart", "value": "1"}])
        case "charge_stop":
            return c("Stop charging", "RCS", "stop",
                     [{"key": "operation", "value": "0"}, {"key": "rcs.terminate", "value": "1"}])
    raise KeyError(f"unknown command {name!r}")


NAMES = [
    "lock", "unlock", "unlock_boot", "flash",
    "ac_on", "ac_off", "defrost_on", "defrost_off", "wheel_heat_on", "wheel_heat_off",
    "seat_heat_driver_on", "seat_heat_driver_off",
    "seat_heat_passenger_on", "seat_heat_passenger_off", "gclean",
    "windows_close", "windows_vent", "windows_open", "sunroof_open", "sunroof_close",
    "sunshade_open", "sunshade_close",
    "charge_start", "charge_stop",
]
