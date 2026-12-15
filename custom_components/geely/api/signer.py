"""HMAC-SHA1 request signature the Geely gateway requires.

The canonical sign string and percent-encoding match the app's SignUtil. The
APAC gateway wants an "application/json; charset=utf-8" Accept and UPPERCASE
X-SIGNATURE / X-TIMESTAMP; EU/NA use the responseformat=3 Accept and lowercase.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import parse_qsl, quote, urlsplit

DEFAULT_ACCEPT = "application/json;responseformat=3"
APAC_ACCEPT = "application/json; charset=utf-8"

_HEX = "0123456789abcdef"
_ALNUM = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def now_ms() -> int:
    return int(time.time() * 1000)


def make_nonce() -> str:
    """Android's nonce format: 3hex-12hex 7alnum 13ts."""
    a = "".join(secrets.choice(_HEX) for _ in range(3))
    b = "".join(secrets.choice(_HEX) for _ in range(12))
    c = "".join(secrets.choice(_ALNUM) for _ in range(7))
    return f"{a}-{b}{c}{now_ms()}"


def _encode(value: str) -> str:
    """Encode a query value like the app: only alphanumerics and *-._ are kept,
    space becomes %20, and / : , are percent-encoded."""
    # Python's quote() always keeps "~"; the app encodes it.
    return quote(value, safe="*-._").replace("~", "%7E")


def sign_string(
    *, method: str, path: str, query: str, accept: str, nonce: str, ts_ms: int, body: str | bytes
) -> str:
    sh = {"x-api-signature-nonce": nonce, "x-api-signature-version": "1.0"}
    canonical_headers = "".join(f"{k}:{sh[k]}\n" for k in sorted(sh))
    pairs = sorted(parse_qsl(query or "", keep_blank_values=True), key=lambda kv: kv[0])
    canonical_query = "&".join(f"{k}={_encode(v)}" for k, v in pairs)
    body_b = body.encode() if isinstance(body, str) else (body or b"")
    md5_b64 = base64.b64encode(hashlib.md5(body_b).digest()).decode()  # noqa: S324
    return "\n".join(
        [accept, canonical_headers, canonical_query, md5_b64, str(ts_ms), method.upper(), path]
    )


class Signer:
    def __init__(self, app_id: str, app_secret: str) -> None:
        self.app_id = app_id
        self._secret = app_secret.encode()

    def sign(
        self, *, method: str, url: str, body: str, accept: str, nonce: str, ts_ms: int
    ) -> str:
        u = urlsplit(url)
        ss = sign_string(
            method=method, path=u.path, query=u.query, accept=accept,
            nonce=nonce, ts_ms=ts_ms, body=body,
        )
        return base64.b64encode(hmac.new(self._secret, ss.encode(), hashlib.sha1).digest()).decode()

    def headers(
        self, *, method: str, url: str, body: str, device_id: str, accept: str = DEFAULT_ACCEPT
    ) -> dict[str, str]:
        """Headers for a standard (EU/NA style) signed request."""
        nonce = make_nonce()
        ts = now_ms()
        sig = self.sign(method=method, url=url, body=body, accept=accept, nonce=nonce, ts_ms=ts)
        return {
            "X-APP-ID": self.app_id,
            "Accept": accept,
            "X-AGENT-TYPE": "android",
            "X-DEVICE-TYPE": "mobile",
            "X-OPERATOR-CODE": "geely",
            "X-DEVICE-IDENTIFIER": device_id,
            "X-ENV-TYPE": "production",
            "X-VERSION": "geelyNew",
            "X-TIMEZONE": "UTC",
            "Accept-Language": "en_US",
            "Content-Type": "application/json; charset=utf-8",
            "X-api-signature-version": "1.0",
            "X-api-signature-nonce": nonce,
            "X-timestamp": str(ts),
            "X-signature": sig,
            "user-agent": "okhttp/4.11.0",
        }
