"""Per-region backend configuration for the Geely Overseas cloud.

app_id/app_secret sign every request (HMAC-SHA1). cert_host provisions the
per-vehicle mTLS client certificate, control_host serves the mTLS vehicle
APIs, and app_host mints the per-session OAuth code (getCode). Values are the
identifiers embedded in the publicly distributed mobile app, not user secrets.

The region is resolved from the vehicle record, not the account country: an
APAC-market car reports saleMarket/tcamMarket "AP".
"""

from __future__ import annotations

CONFIG: dict[str, dict[str, str]] = {
    "EU": {
        "app_id": "GEELYE245",
        "app_secret": "48d6fff3ea19447bbf6f3ed76a608ff9",
        "cert_host": "api.ecloudeu.com",
        "control_host": "apis.ecloudeu.com",
        "app_host": "m-lcmsam-eu.geely.com",
    },
    "NA": {
        "app_id": "GEELYUS",
        "app_secret": "cd3a278dc4e844ca8a1c22f7b2447a0e",
        "cert_host": "api.ecloudus.com",
        "control_host": "apis.ecloudus.com",
        "app_host": "m-lcmsam-us.geely.com",
    },
    "APAC": {
        "app_id": "GEELYE245",
        "app_secret": "5b2e7f2f569e4173a9aea65e0c9133e3",
        "cert_host": "api.ecloudkr.com",
        "control_host": "apis.ecloudkr.com",
        "app_host": "m-lcmsam-kr.geely.com",
    },
}

DEFAULT = "APAC"

# Market codes seen on vehicle records that differ from backend region keys.
MARKET_TO_REGION = {"AP": "APAC"}


def normalize(region: str | None) -> str:
    key = (region or DEFAULT).upper()
    key = MARKET_TO_REGION.get(key, key)
    return key if key in CONFIG else DEFAULT


def config(region: str | None) -> dict[str, str]:
    return CONFIG[normalize(region)]


def is_apac(region: str | None) -> bool:
    return normalize(region) == "APAC"
