"""The "email me a code" page used during setup.

Geely only emails a login code to someone who has solved its GeeTest slider.
This view serves a small page with that slider (GeeTest v4, pointed at Geely's
own captcha server) and forwards the solved result to Geely.

The page is reachable without a Home Assistant login because it opens in a
new browser tab, which carries no API token. It is still protected:

- each setup flow gets its own random 256-bit link token (not the flow id),
- the token expires after 15 minutes and is dropped as soon as the flow ends,
- each token can ask Geely for at most a few codes,
- the page only shows a masked email, and never sees or handles the code:
  the code is typed into Home Assistant's own (authenticated) setup dialog.
"""

from __future__ import annotations

import html
import json
import logging
import secrets
import time
from typing import Any

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant, callback

from .api import ApiError, HttpError
from .api import login as geely_login
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

_PENDING = f"{DOMAIN}_captcha_pending"
_REGISTERED = f"{DOMAIN}_captcha_view"
CAPTCHA_FIELDS = ("lot_number", "captcha_output", "pass_token", "gen_time")
LINK_TTL = 15 * 60  # seconds
MAX_SENDS = 5


def mask_email(email: str) -> str:
    user, _, domain = email.partition("@")
    return f"{user[:1]}***@{domain}" if domain else "***"


@callback
def async_register_pending(hass: HomeAssistant, flow_id: str, info: dict[str, Any]) -> str:
    """Issue (or renew) the captcha link token for ``flow_id``; returns it."""
    if not hass.data.get(_REGISTERED):
        hass.http.register_view(GeelyCaptchaView())
        hass.data[_REGISTERED] = True
    pending: dict[str, dict[str, Any]] = hass.data.setdefault(_PENDING, {})
    _prune(pending)
    for token, entry in pending.items():
        if entry["flow_id"] == flow_id:
            entry.update(info, expires=time.monotonic() + LINK_TTL)
            return token
    token = secrets.token_urlsafe(32)
    pending[token] = {**info, "flow_id": flow_id, "sends": 0,
                      "expires": time.monotonic() + LINK_TTL}
    return token


@callback
def async_remove_pending(hass: HomeAssistant, flow_id: str) -> None:
    pending = hass.data.get(_PENDING, {})
    for token in [t for t, e in pending.items() if e["flow_id"] == flow_id]:
        del pending[token]


def _prune(pending: dict[str, dict[str, Any]]) -> None:
    now = time.monotonic()
    for token in [t for t, e in pending.items() if e["expires"] < now]:
        del pending[token]


def _lookup(hass: HomeAssistant, token: str) -> dict[str, Any] | None:
    pending = hass.data.get(_PENDING, {})
    _prune(pending)
    return pending.get(token)


_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
}


class GeelyCaptchaView(HomeAssistantView):
    url = "/api/geely/captcha/{token}"
    name = "api:geely:captcha"
    requires_auth = False

    async def get(self, request: web.Request, token: str) -> web.Response:
        info = _lookup(request.app["hass"], token)
        if info is None:
            return web.Response(status=404, headers=_HEADERS,
                                text="This setup link has expired. Start again in Home Assistant.")
        return web.Response(text=_page(mask_email(info["email"])), content_type="text/html",
                            headers=_HEADERS)

    async def post(self, request: web.Request, token: str) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        info = _lookup(hass, token)
        if info is None:
            return self.json({"error": "This setup link has expired."}, status_code=404)
        if info["sends"] >= MAX_SENDS:
            return self.json({"error": "Too many codes requested. Restart the setup in Home Assistant."},
                             status_code=429)
        try:
            payload = await request.json()
            captcha = {k: str(payload["captcha"][k]) for k in CAPTCHA_FIELDS}
        except (ValueError, KeyError, TypeError):
            return self.json({"error": "Solve the slider first."}, status_code=400)
        if not all(captcha.values()):
            return self.json({"error": "Solve the slider first."}, status_code=400)

        info["sends"] += 1
        try:
            resp = await hass.async_add_executor_job(
                lambda: geely_login.send_code(
                    email=info["email"], captcha=captcha, country_code=info["country"],
                    idfa=info["idfa"], idfv=info["idfv"],
                )
            )
        except (ApiError, HttpError) as err:
            _LOGGER.warning("Sending the Geely login code failed: %s", err)
            return self.json({"error": "Could not reach the Geely cloud. Try again."}, status_code=502)

        if geely_login.code_sent(resp):
            return self.json({"message": f"Code sent to {mask_email(info['email'])}. "
                                         "It can take a minute to arrive."})
        msg = resp.get("message") or resp.get("msg") or "Geely did not send a code"
        return self.json({"error": f"Could not send the code: {msg}"}, status_code=422)


def _page(masked_email: str) -> str:
    cfg = json.dumps({"captchaId": geely_login.CAPTCHA_ID, "captchaHost": geely_login.CAPTCHA_HOST})
    return _TEMPLATE.replace("__EMAIL__", html.escape(masked_email)).replace("__CONFIG__", cfg)


_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Geely: email me a code</title>
<style>
  :root { color-scheme: light dark; font-family: system-ui, sans-serif; }
  body { max-width: 32rem; margin: 3rem auto; padding: 0 1rem; line-height: 1.5; }
  button { font: inherit; padding: .6rem 1.1rem; border-radius: .4rem; border: 0;
           background: #03a9f4; color: #fff; cursor: pointer; }
  button:disabled { opacity: .5; cursor: default; }
  #status { margin-top: 1rem; }
  #status[data-kind=ok] { color: #2e7d32; }
  #status[data-kind=error] { color: #c62828; }
</style>
</head>
<body>
<h1>Email me a Geely code</h1>
<p>Geely emails a one-time login code to <strong>__EMAIL__</strong> once the
slider puzzle is solved. Press the button, slide the piece into place, then go
back to Home Assistant and enter the code.</p>
<button id="send">Email me a code</button>
<p id="status" role="status" aria-live="polite"></p>
<script>
const CFG = __CONFIG__;
const LOADER_URL = "https://static.geetest.com/v4/gt4.js";
// Geely's captcha build registers window.Geetest; the loader wants Geetest4.
if (!("Geetest4" in window)) {
  Object.defineProperty(window, "Geetest4", { configurable: true, get: () => window.Geetest });
}
const button = document.getElementById("send");
const statusEl = document.getElementById("status");
function show(text, kind) { statusEl.textContent = text; statusEl.dataset.kind = kind || ""; }
function busy(text) { button.disabled = true; show(text); }
function fail(text) { button.disabled = false; show(text, "error"); }

let loader;
function loadGeetest() {
  loader ||= new Promise((resolve, reject) => {
    if (window.initGeetest4) return resolve();
    const s = document.createElement("script");
    s.src = LOADER_URL;
    s.onload = () => resolve();
    s.onerror = () => { loader = null; reject(new Error("Could not load the slider")); };
    document.head.appendChild(s);
  });
  return loader;
}

async function forward(captcha) {
  busy("Asking Geely to send the code...");
  try {
    const r = await fetch(location.pathname, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ captcha: captcha.getValidate() }),
    });
    const j = await r.json().catch(() => ({}));
    if (r.ok) {
      button.disabled = false;
      button.textContent = "Send another code";
      show((j.message || "Code sent.") + " Close this tab and enter the code in Home Assistant.", "ok");
    } else {
      fail(j.error || `Could not send the code (HTTP ${r.status}).`);
    }
  } catch (e) {
    fail("Could not reach Home Assistant. Try again.");
  } finally {
    captcha.destroy && captcha.destroy();
  }
}

button.addEventListener("click", async () => {
  busy("Loading the slider...");
  try { await loadGeetest(); } catch (e) { return fail(e.message); }
  window.initGeetest4({
    captchaId: CFG.captchaId,
    product: "bind",
    apiServers: [CFG.captchaHost],
    protocol: "https://",
    language: "eng",
    // Geely's /load reply omits static_path; without this the loader asks
    // for ".../undefinedwww/js/...".
    debug: { staticPath: "/" },
  }, (captcha) => {
    captcha
      .onReady(() => { busy("Slide the piece into place..."); captcha.showCaptcha(); })
      .onSuccess(() => forward(captcha))
      .onClose(() => fail("Slider closed. Press the button to try again."))
      .onError((err) => fail(`Slider error: ${(err && err.msg) || "unknown"}`));
  });
});
</script>
</body>
</html>
"""
