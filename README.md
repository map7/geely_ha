# Geely for Home Assistant

A custom integration for Geely EVs on the Geely Overseas cloud (EU, NA and
APAC regions; Australian accounts resolve to APAC automatically). It shows
battery, charging, doors, tyres and location, and can send remote commands.
It talks to the same cloud the official app uses, with its own mTLS client
certificate issued during setup.

No credentials ship with this integration. Every user signs in with their own
Geely account and a one-time verification code.

## Install

**HACS:** add this repository as a custom repository (category *Integration*),
install **Geely**, and restart Home Assistant.

**Manual:** copy `custom_components/geely` into your Home Assistant
`config/custom_components/` folder and restart.

## Add your car

1. **Settings → Devices & services → Add integration → Geely.**
2. Enter your Geely account email and two-letter country code (e.g. `AU`).
3. On the next screen, open the **code request page** link. Solve the slider
   puzzle and Geely emails you a verification code. You can also request a
   code from the Geely app's email-login screen instead.
4. Type the code into the Home Assistant dialog and submit. Setup takes 10-30
   seconds while a certificate is issued. Every car on the account is added
   as its own device.

### How setup keeps your account safe

- The code goes only into Home Assistant's own setup dialog, which requires
  you to be signed in to Home Assistant as an admin.
- The code request page opens in a new tab, so it can't use your Home
  Assistant login. Instead each setup gets its own random 256-bit link that
  expires after 15 minutes and stops working when the setup ends. Each link
  can request at most 5 codes, and the page shows only a masked email
  (`d***@example.com`). The page never sees or handles the code.
- Your Geely password is never used or stored. Setup stores the login token
  and the certificate issued for Home Assistant in the config entry, the
  same place every Home Assistant integration keeps its credentials.
- **Download diagnostics** redacts the token, certificate, email, VIN and
  location, so diagnostics are safe to attach to an issue.

If Geely ends the session (for example after a sign-in on another device),
Home Assistant shows a **Reconfigure** prompt. Repeat steps 3-4 with a new code.

## Entities (per car)

| Type           | Entities                                                                                                                                                                |
|----------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Sensor         | Battery, Range, Charger, Time to full, Charge finish, Charge power, Odometer, 12V battery (+ voltage), Tyre pressures (kPa), Interior/Exterior temperature, Last update |
| Binary sensor  | Plugged in, Charging, four doors, Boot, Bonnet, Anything open, Windows, Ignition, Park brake                                                                            |
| Lock           | Doors (lock / unlock all doors)                                                                                                                                         |
| Switch         | Air conditioning, Defrost, Steering wheel heat, Charging                                                                                                                |
| Number         | AC temperature (15.5-28.5 °C, used when AC is switched on)                                                                                                              |
| Select         | Driver / Passenger seat heat (off, 1, 2, 3; assumed state)                                                                                                              |
| Button         | Horn and lights, Unlock boot, Close / Vent / Open windows, G-Clean, Refresh                                                                                             |
| Device tracker | Location                                                                                                                                                                |

Status is read every 2 minutes (change it under **Configure**). After a
command the integration re-reads the status at 10 and 40 seconds. A
successful command only means the cloud accepted it. Switch states change
once the car reports the new state.

Commands that affect security (unlock, unlock boot, open windows) run without
a confirmation prompt. If you put them on a dashboard, add a confirmation to
the card (`tap_action.confirmation`).

## Notes

- The car's telematics unit sleeps a few minutes after the last event when it
  is not charging or driving. While it sleeps, the integration keeps the last
  reading.
- Every 15 minutes a light heartbeat checks that the login is still valid,
  without waking the car.

## Development

```sh
uv venv && uv pip install homeassistant pytest-homeassistant-custom-component
.venv/bin/python -m pytest
```

`custom_components/geely/api/` has no Home Assistant imports and can be used
on its own.

This is a personal interoperability project. It is not affiliated with or
endorsed by Geely. See `ATTRIBUTION.md`.
