"""Config flow for Geely: email -> email code -> vehicles + certificate."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_EMAIL
from homeassistant.core import callback
from homeassistant.helpers import selector

from .api import ApiError, HttpError
from .api import login as geely_login
from .captcha import async_register_pending, async_remove_pending
from .const import (
    CAPTCHA_URL,
    CONF_CERTS,
    CONF_COUNTRY,
    CONF_IDFA,
    CONF_IDFV,
    CONF_OTP,
    CONF_SCAN_MINUTES,
    CONF_TOKEN,
    CONF_USER_ID,
    CONF_VEHICLES,
    DEFAULT_SCAN_MINUTES,
    DOMAIN,
    MAX_SCAN_MINUTES,
    MIN_SCAN_MINUTES,
)

_LOGGER = logging.getLogger(__name__)


class InvalidCode(Exception):
    """Geely did not accept the email code."""


class NoVehicles(Exception):
    """The account has no vehicles."""


def link_account(email: str, otp: str, country: str, idfa: str, idfv: str) -> dict[str, Any]:
    """Log in, list vehicles and provision certificates. Blocking."""
    resp = geely_login.login(email=email, otp=otp, country_code=country, idfa=idfa, idfv=idfv)
    data = resp.get("data") or {}
    token, user_id = data.get("token"), data.get("userId")
    if not token or not user_id:
        raise InvalidCode(resp.get("message") or "code not accepted")
    user_id = str(user_id)

    vehicles = geely_login.list_vehicles(
        cidpsso_token=token, user_id=user_id, country_code=country, idfa=idfa, idfv=idfv
    )
    certs: dict[str, dict[str, str]] = {}
    linked: list[dict[str, Any]] = []
    for v in vehicles:
        vin = geely_login.vehicle_vin(v)
        if not vin:
            continue
        region = geely_login.resolve_region(v)
        if region not in certs:
            certs[region] = geely_login.provision_cert(
                region=region, user_id=user_id, cidpsso_token=token
            )
        linked.append({
            "vin": vin,
            "region": region,
            "name": v.get("vehicleNickName") or v.get("nickName") or v.get("seriesName"),
            "series": v.get("series") or v.get("seriesCode") or v.get("vehicleType"),
            "model_code": v.get("modelCode") or v.get("model"),
            "color": v.get("color") or v.get("colorName"),
            "power_type": v.get("powerType") or v.get("energyType"),
        })
    if not linked:
        raise NoVehicles
    return {CONF_TOKEN: token, CONF_USER_ID: user_id, CONF_CERTS: certs, CONF_VEHICLES: linked}


class GeelyConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._email = ""
        self._country = "AU"
        self._idfa, self._idfv = geely_login.fingerprint()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GeelyOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._email = user_input[CONF_EMAIL].strip()
            self._country = user_input[CONF_COUNTRY].strip().upper() or "AU"
            return await self.async_step_code()

        default_country = (self.hass.config.country or "AU").upper()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_EMAIL): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.EMAIL, autocomplete="email")
                ),
                vol.Required(CONF_COUNTRY, default=default_country): vol.All(
                    str, vol.Length(min=2, max=2)
                ),
            }),
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        self._email = entry_data[CONF_EMAIL]
        self._country = entry_data.get(CONF_COUNTRY, "AU")
        self._idfa = entry_data.get(CONF_IDFA, self._idfa)
        self._idfv = entry_data.get(CONF_IDFV, self._idfv)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return await self.async_step_code()
        return self.async_show_form(
            step_id="reauth_confirm", description_placeholders={"email": self._email}
        )

    async def async_step_code(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        link_token = async_register_pending(self.hass, self.flow_id, {
            "email": self._email, "country": self._country,
            "idfa": self._idfa, "idfv": self._idfv,
        })
        errors: dict[str, str] = {}
        if user_input is not None:
            otp = "".join(user_input[CONF_OTP].split())
            if not otp.isdigit() or not 4 <= len(otp) <= 8:
                errors["base"] = "invalid_code_format"
        if user_input is not None and not errors:
            try:
                linked = await self.hass.async_add_executor_job(
                    link_account, self._email, otp, self._country, self._idfa, self._idfv
                )
            except InvalidCode as err:
                _LOGGER.info("Geely rejected the login code: %s", err)
                errors["base"] = "invalid_code"
            except NoVehicles:
                errors["base"] = "no_vehicles"
            except (ApiError, HttpError) as err:
                _LOGGER.warning("Geely cloud error during setup: %s", err)
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error linking the Geely account")
                errors["base"] = "unknown"
            else:
                return await self._async_finish(linked)

        return self.async_show_form(
            step_id="code",
            data_schema=vol.Schema({
                vol.Required(CONF_OTP): selector.TextSelector(
                    selector.TextSelectorConfig(autocomplete="one-time-code")
                ),
            }),
            errors=errors,
            description_placeholders={
                "email": self._email,
                "captcha_url": CAPTCHA_URL.format(token=link_token),
            },
        )

    async def _async_finish(self, linked: dict[str, Any]) -> ConfigFlowResult:
        async_remove_pending(self.hass, self.flow_id)
        data = {
            CONF_EMAIL: self._email,
            CONF_COUNTRY: self._country,
            CONF_IDFA: self._idfa,
            CONF_IDFV: self._idfv,
            **linked,
        }
        await self.async_set_unique_id(linked[CONF_USER_ID])
        if self.source == SOURCE_REAUTH:
            self._abort_if_unique_id_mismatch(reason="wrong_account")
            return self.async_update_reload_and_abort(self._get_reauth_entry(), data=data)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=self._email, data=data)

    @callback
    def async_remove(self) -> None:
        async_remove_pending(self.hass, self.flow_id)


class GeelyOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_SCAN_MINUTES, DEFAULT_SCAN_MINUTES)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(CONF_SCAN_MINUTES, default=current): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=MIN_SCAN_MINUTES, max=MAX_SCAN_MINUTES, step=1,
                        unit_of_measurement="min", mode=selector.NumberSelectorMode.BOX,
                    )
                ),
            }),
        )
