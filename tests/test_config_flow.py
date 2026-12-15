"""Setup flow: email -> verification code -> entry, and the captcha link."""

from unittest.mock import patch

import pytest

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.geely.captcha import MAX_SENDS
from custom_components.geely.config_flow import InvalidCode
from custom_components.geely.const import DOMAIN

LINKED = {
    "token": "tok", "user_id": "42",
    "certs": {"APAC": {"cert_pem": "C", "key_pem": "K", "device_id": "D"}},
    "vehicles": [{"vin": "LTEST000000000001", "region": "APAC", "name": "EX5"}],
}


@pytest.fixture(autouse=True)
async def setup_http(hass: HomeAssistant):
    from homeassistant.setup import async_setup_component
    assert await async_setup_component(hass, "http", {})


async def _start(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"email": "driver@example.com", "country_code": "au"})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "code"
    return result


async def test_full_flow(hass: HomeAssistant):
    result = await _start(hass)
    url = result["description_placeholders"]["captcha_url"]
    assert result["flow_id"] not in url  # link token is separate from the flow id

    with patch("custom_components.geely.config_flow.link_account", return_value=LINKED) as link, \
         patch("custom_components.geely.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"otp": " 123 456 "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert link.call_args.args[1] == "123456"
    assert result["data"]["country_code"] == "AU"
    assert result["result"].unique_id == "42"


async def test_bad_code_format_and_rejected_code(hass: HomeAssistant):
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"otp": "abc"})
    assert result["errors"] == {"base": "invalid_code_format"}
    with patch("custom_components.geely.config_flow.link_account", side_effect=InvalidCode("no")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"otp": "111111"})
    assert result["errors"] == {"base": "invalid_code"}


async def test_captcha_link(hass: HomeAssistant, hass_client_no_auth):
    result = await _start(hass)
    url = result["description_placeholders"]["captcha_url"]
    client = await hass_client_no_auth()

    page = await client.get(url)
    assert page.status == 200
    text = await page.text()
    assert "d***@example.com" in text and "driver@example.com" not in text

    assert (await client.get("/api/geely/captcha/guess")).status == 404

    captcha = {"captcha": {"lot_number": "a", "captcha_output": "b", "pass_token": "c", "gen_time": "d"}}
    with patch("custom_components.geely.api.login.send_code", return_value={"success": True}) as send:
        for _ in range(MAX_SENDS):
            assert (await client.post(url, json=captcha)).status == 200
        assert (await client.post(url, json=captcha)).status == 429
    assert send.call_args.kwargs["email"] == "driver@example.com"

    # Ending the flow kills the link.
    hass.config_entries.flow.async_abort(result["flow_id"])
    assert (await client.get(url)).status == 404
