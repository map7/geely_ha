"""Authenticated client for one vehicle on the Geely Overseas cloud.

Holds the long-lived cidpsso login token plus the per-account mTLS
certificate, and mints/rotates the short-lived session JWT used for the
control-host calls. All methods block: run them in an executor.
"""

from __future__ import annotations

import json
import secrets
import threading
import time
import uuid
from typing import Any

from . import commands, http, regions
from .signer import APAC_ACCEPT, Signer, make_nonce, now_ms

CLIENT_ID = "OOGLE0000APPE64ARM64264T31485278"
VEHICLE_SERIES = "E245-J1"
VEHICLE_MODEL = "E245-J1"

# Response codes that mean the login is dead (needs a new email code).
AUTH_FAILURE_CODES = {"60000000", "60000001", "60000110", "1402"}


class GeelyError(Exception):
    """Base error."""


class AuthError(GeelyError):
    """The stored login was rejected; the user must log in again."""


class ApiError(GeelyError):
    """The cloud answered with an error or something unparseable."""


class ControlError(ApiError):
    """The gateway refused a command."""


def _parse(raw: str, what: str, status: int) -> dict[str, Any]:
    try:
        j = json.loads(raw)
    except ValueError as err:
        raise ApiError(f"{what}: non-JSON response (HTTP {status}): {raw[:200]}") from err
    if not isinstance(j, dict):
        raise ApiError(f"{what}: unexpected response (HTTP {status}): {raw[:200]}")
    return j


def _success(j: dict) -> bool:
    return str(j.get("code")) == "1000"


def _auth_failure(j: dict) -> bool:
    return str(j.get("code")) in AUTH_FAILURE_CODES


class GeelyClient:
    def __init__(
        self,
        *,
        region: str,
        cidpsso_token: str,
        user_id: str,
        email: str,
        vin: str,
        cert_pem: str,
        key_pem: str,
        device_id: str | None = None,
        vehicle_series: str | None = None,
        vehicle_model: str | None = None,
    ) -> None:
        cfg = regions.config(region)
        self.region = regions.normalize(region)
        self.vin = vin
        self._app_id = cfg["app_id"]
        self._cert_host = cfg["cert_host"]
        self._control_host = cfg["control_host"]
        self._app_host = cfg["app_host"]
        self._token = cidpsso_token
        self._user_id = str(user_id)
        self._email = email
        self._cert_pem = cert_pem
        self._key_pem = key_pem
        self._device_id = device_id or secrets.token_hex(16)
        self._series = vehicle_series or VEHICLE_SERIES
        self._model = vehicle_model or VEHICLE_MODEL
        self._signer = Signer(cfg["app_id"], cfg["app_secret"])
        self._mtls_ctx = None
        self._jwt: str | None = None
        self._jwt_uid: str | None = None
        self._jwt_exp = 0.0
        self._lock = threading.Lock()

    # ---- reads ----

    def vehicle_status(self) -> dict[str, Any]:
        """Freshest uploaded snapshot (the empty latest=/target= flags matter)."""
        path = f"/remote-control/vehicle/status/{self.vin}?userId={self._user_id}&latest=&target="
        return self._authed_control("GET", path)

    def scheduled_charging(self) -> dict[str, Any]:
        return self._authed_control("GET", f"/charge-server/ecarx_charge_set/{self.vin}?bizType=6")

    def capabilities(self) -> list[dict[str, Any]]:
        path = (f"/geelyTCAccess/tcservices/capability/{self.vin}"
                "?pageSize=2000&pageIndex=1&vehicleType=0&sortField=&direction=")
        return (self._authed_control("GET", path).get("data") or {}).get("list") or []

    # ---- commands ----

    def send_command(self, name: str, *, temp: object = None, level: object = None) -> commands.Command:
        """Send a registry command. Success means the gateway accepted it, not
        that the car has acted yet."""
        c = commands.build(name, temp=temp, level=level)
        self._control(c.service, c.params, command=c.command, duration=c.duration)
        return c

    # ---- auth / session ----

    def check_login(self) -> bool:
        """Heartbeat: exercise the cidpsso login without touching the car."""
        self._access_code()
        return True

    def ensure_jwt(self) -> str:
        with self._lock:
            if self._jwt is None or time.time() > self._jwt_exp - 60:
                self._refresh_jwt()
            assert self._jwt is not None
            return self._jwt

    def _refresh_jwt(self) -> None:
        if regions.is_apac(self.region):
            d = self._apac_session_exchange()
        else:
            code = self._access_code()
            status, raw = self._mtls_send(
                "POST", "/auth/account/session/secure?identity_type=geelyos",
                json.dumps({"authCode": code}),
            )
            j = _parse(raw, "session/secure", status)
            if not _success(j):
                raise ApiError(f"session/secure failed: {j}")
            d = j.get("data") or {}
        self._jwt = d.get("accessToken")
        self._jwt_uid = str(d.get("userId") or self._user_id)
        self._jwt_exp = time.time() + int(d.get("expiresIn") or 7200)
        if not self._jwt:
            raise ApiError("session exchange returned no access token")

    def _access_code(self) -> str:
        """One-time OAuth access code, minted on the region's app host."""
        headers = {
            "token": self._token,
            "user-agent": "okhttp/4.11.0",
            "content-type": "application/json; charset=utf-8",
        }
        status, raw = http.request(
            host=self._app_host, method="POST", path="/cidpsso/oauth2/v1/getCode",
            headers=headers, body=json.dumps({"state": str(uuid.uuid4())}), timeout=15,
        )
        j = _parse(raw, "getCode", status)
        if _auth_failure(j):
            raise AuthError(f"cidpsso token rejected: {j}")
        if str(j.get("code")) != "10000000":
            raise ApiError(f"getCode failed: {j}")
        return (j.get("data") or {}).get("accessCode")

    def _apac_session_exchange(self) -> dict[str, Any]:
        code = self._access_code()
        body = json.dumps({"identityType": "geelyos", "authCode": code, "receiverId": self._email})
        host = self._cert_host
        path = "/auth-center/account/session"
        nonce = make_nonce()
        ts = now_ms()
        sig = self._signer.sign(method="POST", url=f"https://{host}{path}", body=body,
                                accept=APAC_ACCEPT, nonce=nonce, ts_ms=ts)
        headers = {
            "Accept": APAC_ACCEPT,
            "X-APP-ID": self._app_id,
            "X-CLIENT-TYPE": "2",
            "X-ENV-TYPE": "production",
            "X-OPERATOR-CODE": "GEELY",
            "X-VIN-ID": self.vin,
            "urlname": "user-api",
            "Authorization": self._token,
            "Content-Type": "application/json; charset=utf-8",
            "X-api-signature-version": "1.0",
            "X-api-signature-nonce": nonce,
            "X-TIMESTAMP": str(ts),
            "X-SIGNATURE": sig,
            "user-agent": "okhttp/4.11.0",
        }
        status, raw = http.request(host=host, method="POST", path=path, headers=headers,
                                   body=body, timeout=15)
        j = _parse(raw, "apac session", status)
        if str(j.get("resultCode")) == "0":
            return j
        if _auth_failure({"code": j.get("resultCode")}):
            raise AuthError(f"APAC session rejected: {j}")
        raise ApiError(f"APAC session failed: {j}")

    def _control(self, service_id: str, parameters: list, *, command: str, duration: int) -> dict:
        self.ensure_jwt()
        body = json.dumps({
            "command": command, "creator": "tc", "serviceId": service_id,
            "serviceParameters": parameters,
            "timestamp": str(now_ms()),
            "userId": self._jwt_uid or self._user_id,
            "operationScheduling": {
                "duration": duration, "interval": 0, "occurs": 1, "recurrentOperation": False,
            },
        })
        j = self._authed_control("PUT", f"/remote-control/vehicle/telematics/{self.vin}", body)
        if _success(j) and j.get("success") in (True, "true"):
            return j
        raise ControlError(f"{service_id} refused: {j.get('message') or j.get('code')}")

    def _authed_control(self, method: str, path: str, body: str = "") -> dict[str, Any]:
        """Call the mTLS control host with the session JWT. Refreshes once on a
        mid-call JWT invalidation (code 1402, e.g. the phone app logged in)."""
        j = self._do_control(method, path, body)
        if str(j.get("code")) == "1402":
            with self._lock:
                self._jwt = None
                self._jwt_exp = 0
            j = self._do_control(method, path, body)
        if _auth_failure(j):
            raise AuthError(f"{path} auth-rejected: {j}")
        return j

    def _do_control(self, method: str, path: str, body: str) -> dict[str, Any]:
        status, raw = self._mtls_send(method, path, body, with_jwt=True)
        return _parse(raw, path.split("?")[0], status)

    def _mtls_send(self, method: str, path: str, body: str, *, with_jwt: bool = False) -> tuple[int, str]:
        jwt = self.ensure_jwt() if with_jwt else None
        headers = self._signer.headers(method=method, url=f"https://{self._control_host}{path}",
                                       body=body, device_id=self._device_id)
        if jwt:
            headers.update({
                "Authorization": jwt,
                "X-CLIENT-ID": CLIENT_ID,
                "X-VEHICLE-SERIES": self._series,
                "X-VEHICLE-MODEL": self._model,
                "X-Vehicle-IDENTIFIER": self.vin,
            })
        if self._mtls_ctx is None:
            self._mtls_ctx = http.build_context(self._cert_pem, self._key_pem)
        return http.request(host=self._control_host, method=method, path=path,
                            headers=headers, body=body, ctx=self._mtls_ctx, timeout=30)
