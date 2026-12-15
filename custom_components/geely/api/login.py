"""One-time account onboarding.

Have Geely email a login code (after a solved GeeTest slider), exchange it for
a login token, list the account's vehicles, and provision this integration's
own mTLS client certificate. All functions block: run them in an executor.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
import uuid
from typing import Any

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from . import http, regions
from .client import ApiError
from .signer import DEFAULT_ACCEPT, Signer, make_nonce, now_ms

LOGIN_HOST = "access-app-global.geely.com"
APP_HOST = "m-lcmsam-eu.geely.com"  # v2 vehicle list
APAC_APP_HOST = "m-lcmsam-kr.geely.com"  # v1 fallback (APAC)

# Geely's self-hosted GeeTest v4 deployment, used by the login slider.
CAPTCHA_ID = "4c1ef89633cbab987d1ee170115a8dd4"
CAPTCHA_HOST = "captcha4.geely.com"


def fingerprint() -> tuple[str, str]:
    """A stable (idfa, idfv) device fingerprint for this install."""
    return str(uuid.uuid4()).upper(), str(uuid.uuid4()).upper()


def _json(raw: str, what: str, status: int) -> dict[str, Any]:
    try:
        j = json.loads(raw)
    except ValueError as err:
        raise ApiError(f"{what}: non-JSON response (HTTP {status})") from err
    return j if isinstance(j, dict) else {}


def ios_headers(
    *, token: str | None = None, user_id: str | None = None, country_code: str = "GB",
    idfa: str | None = None, idfv: str | None = None,
) -> dict[str, str]:
    """Headers mimicking the Geely iOS app (needed by cidpsso/cidpcar)."""
    rt = int(time.time() * 1000)
    h = {
        "Content-Type": "application/json",
        "User-Agent": "geely/1.9.8 (iPhone; iOS 26.3.1; Scale/3.00)",
        "version": "1.9.8",
        "devicename": "Home Assistant",
        "model": "iPhone",
        "system-flag": "1",
        "systemversion": "26.3.1",
        "countrycode": country_code,
        "accept-language": "en-GB",
        "lang": "en-GB",
        "accept": "*/*",
        "devicehardwareidfa": idfa or str(uuid.uuid4()).upper(),
        "devicehardwareidfv": idfv or str(uuid.uuid4()).upper(),
        "requesttime": str(rt),
        "requestid": f"{rt}{secrets.token_hex(6)}",
    }
    if token:
        h["token"] = token
    if user_id:
        h["userid"] = str(user_id)
    return h


def send_code(
    *, email: str, captcha: dict[str, str], country_code: str = "GB",
    idfa: str | None = None, idfv: str | None = None,
) -> dict[str, Any]:
    """Ask Geely to email a login code. ``captcha`` is GeeTest's getValidate()
    result: lot_number, captcha_output, pass_token, gen_time."""
    body = json.dumps({
        "captchaType": "2", "platform": "ios-login", "captchaScene": "101",
        "email": email,
        "lotNumber": str(captcha["lot_number"]),
        "captchaOutput": str(captcha["captcha_output"]),
        "passToken": str(captcha["pass_token"]),
        "genTime": str(captcha["gen_time"]),
    })
    status, raw = http.request(
        host=LOGIN_HOST, method="POST", path="/cidpsso/captcha/v3/getCaptcha",
        headers=ios_headers(country_code=country_code, idfa=idfa, idfv=idfv), body=body, timeout=20,
    )
    return _json(raw, "send code", status)


def code_sent(resp: dict[str, Any]) -> bool:
    return resp.get("success") is True or str(resp.get("code")) == "10000000"


def login(
    *, email: str, otp: str, country_code: str = "GB",
    idfa: str | None = None, idfv: str | None = None,
) -> dict[str, Any]:
    """Exchange an email code for a cidpsso session (data.token, data.userId)."""
    body = json.dumps({
        "countryCode": country_code, "account": email, "code": otp,
        "registerSource": 102, "loginType": 3, "accountType": 2,
    })
    status, raw = http.request(
        host=LOGIN_HOST, method="POST", path="/cidpsso/user/v3/login",
        headers=ios_headers(country_code=country_code, idfa=idfa, idfv=idfv), body=body, timeout=20,
    )
    return _json(raw, "login", status)


def list_vehicles(
    *, cidpsso_token: str, user_id: str, country_code: str = "GB",
    idfa: str | None = None, idfv: str | None = None,
) -> list[dict[str, Any]]:
    """Vehicles on the account: global v2 endpoint, then APAC v1 if empty."""
    headers = ios_headers(token=cidpsso_token, user_id=user_id, country_code=country_code,
                          idfa=idfa, idfv=idfv)
    for host, path in (
        (APP_HOST, "/cidpcar/vehicleOwner/v2/controlCars"),
        (APAC_APP_HOST, "/cidpcar/vehicleOwner/v1/listControlCars"),
    ):
        status, raw = http.request(host=host, method="GET", path=path, headers=headers, timeout=20)
        try:
            data = _json(raw, "vehicles", status).get("data")
        except ApiError:
            data = None
        if isinstance(data, list) and data:
            return [v for v in data if isinstance(v, dict)]
    return []


def vehicle_vin(vehicle: dict[str, Any]) -> str | None:
    return vehicle.get("vin") or vehicle.get("vinCode")


def resolve_region(vehicle: dict[str, Any]) -> str:
    """Telematics region for a /controlCars vehicle record."""
    tsp = vehicle.get("tspInfo")
    if isinstance(tsp, list):
        for e in tsp:
            if isinstance(e, dict) and e.get("serviceRegion"):
                return regions.normalize(str(e["serviceRegion"]))
    edge = vehicle.get("edgeInfo")
    if isinstance(edge, dict) and edge.get("code"):
        return regions.normalize(str(edge["code"]))
    if vehicle.get("serviceRegion"):
        return regions.normalize(str(vehicle["serviceRegion"]))
    for k in ("saleMarket", "tcamMarket"):
        if vehicle.get(k):
            return regions.normalize(str(vehicle[k]))
    return regions.DEFAULT


def provision_cert(*, region: str, user_id: str, cidpsso_token: str) -> dict[str, str]:
    """Generate an EC P-256 key + CSR and have the region's cert host sign it.

    Returns {cert_pem, key_pem, device_id}.
    """
    cfg = regions.config(region)
    cert_host = cfg["cert_host"]

    key = ec.generate_private_key(ec.SECP256R1())
    csr_pem = _build_csr(key, user_id)
    device_id = hashlib.sha256(f"{user_id}_geely_ha".encode()).hexdigest()

    check_code = _cert_info(cert_host, cfg, user_id)
    cert_pem = _cert_file(cert_host, cfg, csr_pem, cidpsso_token, device_id, check_code, user_id)
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode()
    return {"cert_pem": cert_pem, "key_pem": key_pem, "device_id": device_id}


def _build_csr(key: ec.EllipticCurvePrivateKey, user_id: str) -> str:
    cn = hashlib.sha256(str(user_id).encode()).hexdigest()[:8]
    subject = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "CN"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "ZheJiang"),
        x509.NameAttribute(NameOID.LOCALITY_NAME, "Hangzhou"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "ECARX"),
        x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "CloudDept"),
        x509.NameAttribute(NameOID.COMMON_NAME, cn),
    ])
    csr = x509.CertificateSigningRequestBuilder().subject_name(subject).sign(key, hashes.SHA256())
    return csr.public_bytes(serialization.Encoding.PEM).decode()


def _cert_info(cert_host: str, cfg: dict[str, str], user_id: str) -> str:
    body = json.dumps({"checkValue": str(user_id)})
    headers = _cert_headers(cfg, "POST", f"https://{cert_host}/auth/cert/info", body)
    status, raw = http.request(host=cert_host, method="POST", path="/auth/cert/info",
                               headers=headers, body=body, timeout=20)
    j = _json(raw, "cert/info", status)
    if str(j.get("code")) != "1000":
        raise ApiError(f"cert/info failed: {j}")
    return (j.get("data") or {}).get("checkCode")


def _cert_file(
    cert_host: str, cfg: dict[str, str], csr_pem: str, token: str,
    device_id: str, check_code: str, user_id: str,
) -> str:
    def post(extra: dict[str, str]) -> dict[str, Any]:
        body = json.dumps({
            "csr": csr_pem, "identityType": "geelyos",
            "accessToken": token, "deviceId": device_id, **extra,
        })
        headers = _cert_headers(cfg, "POST", f"https://{cert_host}/auth/cert/file", body)
        status, raw = http.request(host=cert_host, method="POST", path="/auth/cert/file",
                                   headers=headers, body=body, timeout=30)
        return _json(raw, "cert/file", status)

    j = post({"checkCode": check_code})
    # APAC names the challenge `checkValue` and answers 8200 to `checkCode`.
    # Retry once with a fresh challenge.
    hint = str(j.get("hint") or j.get("message") or "").lower()
    if str(j.get("code")) == "8200" and "checkvalue" in hint:
        j = post({"checkValue": _cert_info(cert_host, cfg, user_id)})
    if str(j.get("code")) != "1000":
        raise ApiError(f"cert/file failed: {j}")
    return (j.get("data") or {}).get("cert")


def _cert_headers(cfg: dict[str, str], method: str, url: str, body: str) -> dict[str, str]:
    """Minimal EU-style signer for /auth/cert/* (no device/timezone headers)."""
    signer = Signer(cfg["app_id"], cfg["app_secret"])
    nonce = make_nonce()
    ts = now_ms()
    sig = signer.sign(method=method, url=url, body=body, accept=DEFAULT_ACCEPT, nonce=nonce, ts_ms=ts)
    return {
        "X-APP-ID": cfg["app_id"],
        "Accept": DEFAULT_ACCEPT,
        "X-AGENT-TYPE": "android",
        "X-DEVICE-TYPE": "mobile",
        "X-OPERATOR-CODE": "geely",
        "X-ENV-TYPE": "production",
        "X-VERSION": "geelyNew",
        "Content-Type": "application/json; charset=utf-8",
        "X-api-signature-version": "1.0",
        "X-api-signature-nonce": nonce,
        "X-timestamp": str(ts),
        "X-signature": sig,
        "user-agent": "okhttp/4.11.0",
    }
