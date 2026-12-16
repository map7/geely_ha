"""Constants for the Geely integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "geely"
MANUFACTURER: Final = "Geely"

CONF_COUNTRY: Final = "country_code"
CONF_OTP: Final = "otp"
CONF_TOKEN: Final = "token"
CONF_USER_ID: Final = "user_id"
CONF_IDFA: Final = "idfa"
CONF_IDFV: Final = "idfv"
CONF_CERTS: Final = "certs"
CONF_VEHICLES: Final = "vehicles"
CONF_SCAN_MINUTES: Final = "scan_minutes"

DEFAULT_SCAN_MINUTES: Final = 2
MIN_SCAN_MINUTES: Final = 1
MAX_SCAN_MINUTES: Final = 60

# Keeps the long-lived login in use and notices a revoked one between polls.
HEARTBEAT_INTERVAL: Final = timedelta(minutes=15)

# Cars take a few seconds to act and report; re-read after a command.
FOLLOW_UP_POLLS: Final = (10, 40)

CAPTCHA_URL: Final = "/api/geely/captcha/{token}"

# Public-domain EX5 photo (plate blurred) used as the map marker.
CAR_PICTURE_URL: Final = "/geely_static/car.jpg"
