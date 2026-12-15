"""Minimal blocking HTTPS/1.1 client over a raw TLS socket.

The Geely gateway needs OpenSSL's legacy server-connect option (its servers
don't advertise RFC 5746 renegotiation, which OpenSSL 3 rejects by default),
some hosts close without a TLS close_notify, and the mTLS control host uses a
private PKI. All three are simplest to handle on a raw socket, so every call
opens a fresh "Connection: close" request and reads to EOF.

These functions block: call them from an executor, never the event loop.
"""

from __future__ import annotations

import os
import socket
import ssl
import tempfile
import time

DEFAULT_TIMEOUT = 30
MAX_RESPONSE = 2_000_000

# Not exposed by every Python build; values are OpenSSL's.
_OP_LEGACY_SERVER_CONNECT = getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)
_OP_IGNORE_UNEXPECTED_EOF = getattr(ssl, "OP_IGNORE_UNEXPECTED_EOF", 0x80)


class HttpError(Exception):
    """Transport-level failure talking to a Geely host."""


def build_context(cert_pem: str | None = None, key_pem: str | None = None) -> ssl.SSLContext:
    """TLS context for Geely hosts, optionally presenting an mTLS client cert.

    Geely hosts use a private PKI, so the server chain is not verified.
    """
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    ctx.options |= _OP_LEGACY_SERVER_CONNECT | _OP_IGNORE_UNEXPECTED_EOF
    if cert_pem and key_pem:
        # load_cert_chain only reads files; keep them just long enough to load.
        fd, path = tempfile.mkstemp(prefix="geely_", suffix=".pem")
        try:
            with os.fdopen(fd, "w") as fh:
                fh.write(cert_pem.strip() + "\n" + key_pem.strip() + "\n")
            ctx.load_cert_chain(path)
        finally:
            os.unlink(path)
    return ctx


_DEFAULT_CTX: ssl.SSLContext | None = None


def default_context() -> ssl.SSLContext:
    global _DEFAULT_CTX  # noqa: PLW0603
    if _DEFAULT_CTX is None:
        _DEFAULT_CTX = build_context()
    return _DEFAULT_CTX


def request(
    *,
    host: str,
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    body: str = "",
    ctx: ssl.SSLContext | None = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[int, str]:
    """Perform one request. Returns (status, body_text)."""
    ctx = ctx or default_context()
    body_b = body.encode("utf-8") if body else b""
    hdrs = dict(headers or {})
    hdrs["Host"] = host
    hdrs["Connection"] = "close"
    hdrs["Content-Length"] = str(len(body_b))
    lines = [f"{method.upper()} {path} HTTP/1.1"] + [f"{k}: {v}" for k, v in hdrs.items()]
    payload = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_b

    deadline = time.monotonic() + timeout
    buf = bytearray()
    try:
        with socket.create_connection((host, 443), timeout=timeout) as raw:
            with ctx.wrap_socket(raw, server_hostname=host) as sock:
                sock.sendall(payload)
                while len(buf) <= MAX_RESPONSE:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise HttpError(f"timeout talking to {host}")
                    sock.settimeout(remaining)
                    try:
                        chunk = sock.recv(16384)
                    except ssl.SSLEOFError:
                        break
                    if not chunk:
                        break
                    buf += chunk
    except HttpError:
        raise
    except (OSError, ssl.SSLError) as err:
        raise HttpError(f"{host}: {type(err).__name__}: {err}") from err

    head, _, rest = bytes(buf).partition(b"\r\n\r\n")
    head_text = head.decode("latin-1")
    try:
        status = int(head_text.split(None, 2)[1])
    except (IndexError, ValueError):
        status = 0
    if "transfer-encoding: chunked" in head_text.lower():
        rest = _dechunk(rest)
    return status, rest.decode("utf-8", errors="replace")


def _dechunk(data: bytes) -> bytes:
    out = bytearray()
    pos = 0
    while pos < len(data):
        nl = data.find(b"\r\n", pos)
        if nl < 0:
            break
        try:
            size = int(data[pos:nl].split(b";")[0].strip(), 16)
        except ValueError:
            break
        if size == 0:
            break
        pos = nl + 2
        out += data[pos : pos + size]
        pos += size + 2
    return bytes(out)
