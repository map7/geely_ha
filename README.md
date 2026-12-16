<p align="center">
  <img src="custom_components/geely/brand/icon@2x.png" alt="Geely EX5" width="180">
</p>

<h1 align="center">Geely for Home Assistant</h1>

<p align="center">
  Battery, charging, climate, doors, windows, sunroof, location and service data
  for Geely EVs, with remote control, right inside Home Assistant.
</p>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5?style=for-the-badge" alt="HACS Custom"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.3%2B-03A9F4?style=for-the-badge&logo=homeassistant&logoColor=white" alt="Home Assistant 2025.3+">
  <img src="https://img.shields.io/badge/IoT%20class-cloud%20polling-6E7781?style=for-the-badge" alt="Cloud polling">
  <img src="https://img.shields.io/badge/region-EU%20%7C%20NA%20%7C%20APAC-2E7D32?style=for-the-badge" alt="EU, NA and APAC">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-yellow?style=for-the-badge" alt="MIT license"></a>
</p>

---

Geely for Home Assistant talks to the **Geely Overseas cloud**, the same backend
the official Geely app uses. It reads your car's status and sends the same
remote commands the app does. It was built and tested on a **Geely EX5**
(Galaxy E5) on an Australian account, and supports the EU, NA and APAC
regions (Australian accounts resolve to APAC automatically).

**No credentials ship with it.** Everyone signs in with their own Geely
account and a one-time verification code, and the integration issues its own
client certificate so it never shares the phone app's session.

## ✨ Features

### 🔋 Battery and charging
- Battery level, range, charger state (disconnected / plugged in / charging)
- Live charge power (AC and DC), time to full and an estimated finish time
- Start and stop charging
- Charging schedule: on/off with its start and end times

### ❄️ Climate
- Air conditioning on/off with a target temperature (15.5-28.5 °C)
- Front defrost and steering wheel heat
- Driver and passenger seat heat (off, 1, 2, 3)
- **G-Clean**: remote cabin air purification before you get in
- Interior and exterior temperature

### 🔒 Security
- Lock and unlock all doors
- Unlock the boot
- Horn and lights

### 🚪 Doors, windows and roof
- Every door, the boot and the bonnet: open or closed
- Windows open/closed, plus **Close**, **Vent** and **Open** commands
- **Sunroof** and **sunshade**: state, open and close

### 📍 Location
- Device tracker with GPS position and heading, shown on the map as a little
  picture of the car

### 🛠️ Health, service and efficiency
- Odometer, 12V battery level and voltage
- Tyre pressures (shown in kPa or any unit you pick) and tyre temperatures
- Tyre pressure and tyre temperature warnings
- Service due: days and distance remaining, plus a "service due" alert
- Average and trip energy consumption (kWh/100 km), Trip A / Trip B, average speed

### 🧩 Home Assistant extras
- Config flow setup, reauthentication when Geely ends the session, options for
  the refresh interval
- Redacted **diagnostics** download, safe to attach to an issue
- Every car on an account becomes its own device

## 📦 Installation

### HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=map7&repository=geely_ha&category=integration)

1. In HACS, open the menu → **Custom repositories**.
2. Add `https://github.com/map7/geely_ha` with category **Integration**.
3. Install **Geely** and restart Home Assistant.

### Manual

Copy `custom_components/geely` into your Home Assistant `config/custom_components/`
folder and restart Home Assistant.

## 🚗 Add your car

[![Open your Home Assistant instance and start setting up Geely.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=geely)

1. **Settings → Devices & services → Add integration → Geely.**
2. Enter your Geely account email and two-letter country code (e.g. `AU`).
3. Open the **code request page** link, solve the slider puzzle, and Geely
   emails you a verification code. You can also request the code from the
   Geely app's email-login screen instead.
4. Type the code into the Home Assistant dialog. Setup takes 10-30 seconds
   while a certificate is issued. Every car on the account is added.

If Geely ends the session (for example after a sign-in on another device),
Home Assistant shows a **Reconfigure** prompt: repeat steps 3-4 with a new code.

<details>
<summary><b>🔐 How setup keeps your account safe</b></summary>

- The code goes only into Home Assistant's own setup dialog, which needs an
  admin login.
- The code request page opens in a new tab, so it can't use your Home
  Assistant login. Instead each setup gets its own random 256-bit link that
  expires after 15 minutes and stops working when setup ends. Each link can
  request at most 5 codes, and the page shows only a masked email
  (`d***@example.com`). The page never sees or handles the code.
- Your Geely password is never used or stored. The login token and the
  certificate issued for Home Assistant live in the config entry, where every
  integration keeps its credentials.
- **Download diagnostics** redacts the token, certificate, email, VIN and location.

</details>

## 📊 Dashboard

[`docs/dashboard.yaml`](docs/dashboard.yaml) is a ready-made four-column
sections view laid out to fit a 1920x1080 screen:

| Column | What's in it |
|---|---|
| **My Geely + Charging** | Battery, range, lock, anything open, charger, power, time to full, finish time, charging toggle, schedule, 3-day battery graph |
| **Climate** | Cabin and outside temperature, AC with temperature buttons, defrost, wheel heat, seat heat, sunshade, G-Clean |
| **Doors & windows + Health** | Each door, boot, bonnet, windows, sunroof, Close / Vent / Open, odometer, 12V battery, tyres, park brake, warnings |
| **Location + Service** | Map with the car picture, horn and lights, unlock boot, service due, consumption, trip meters |

Unlocking, opening windows, opening the sunroof, unlocking the boot and the
horn all ask for confirmation in that view. Commands run without confirmation
when called from automations or other cards, so add `tap_action.confirmation`
to any card of your own that triggers them.

## 🧾 Entities (per car)

| Type             | Entities                                                                                                                                                                    |
|------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Sensor           | Battery, Range, Charger, Time to full, Charge finish, Charge power, Odometer, 12V battery (+ voltage), Tyre pressures, Interior/Exterior temperature, Last update            |
| Sensor (service) | Service due in (days, km), Average consumption, Trip consumption, Trip A, Trip B, Average speed, Charge schedule start/end, Tyre temperatures (diagnostic)                  |
| Binary sensor    | Plugged in, Charging, four doors, Boot, Bonnet, Anything open, Windows, Ignition, Park brake, Service due, Tyre pressure warning, Tyre temperature warning, Charge schedule |
| Lock             | Doors (lock / unlock all doors)                                                                                                                                             |
| Cover            | Sunroof, Sunshade (open / close)                                                                                                                                            |
| Switch           | Air conditioning, Defrost, Steering wheel heat, Charging                                                                                                                    |
| Number           | AC temperature (15.5-28.5 °C, used when AC is switched on)                                                                                                                  |
| Select           | Driver / Passenger seat heat (off, 1, 2, 3; assumed state)                                                                                                                  |
| Button           | Horn and lights, Unlock boot, Close / Vent / Open windows, G-Clean, Refresh                                                                                                 |
| Device tracker   | Location (shown on the map as a small picture of the car)                                                                                                                   |

## ⚙️ How it works

- Status is read every **2 minutes** (change it under **Configure**). After a
  command, the status is re-read at 10 and 40 seconds. A successful command
  means the cloud accepted it; switch and cover states change once the car
  reports the new state.
- The car's telematics unit **sleeps** a few minutes after the last event
  when it isn't charging or driving. While it sleeps, the integration keeps
  the last reading instead of marking everything unavailable.
- Every 15 minutes a light **heartbeat** checks the login is still valid,
  without waking the car.

## ❓ FAQ

<details>
<summary><b>Can I see the car's cameras?</b></summary>

No. The EX5's account doesn't offer any remote camera, 360° view or dashcam
feature, so there is nothing for the integration to show.
</details>

<details>
<summary><b>Why don't brake and washer fluid show?</b></summary>

The car reports them as numeric codes whose meaning isn't documented
anywhere, so they're left out rather than guessed.
</details>

<details>
<summary><b>Can I open the sunroof part-way?</b></summary>

No. Geely's cloud ignores the requested position and opens it fully, so the
sunroof and sunshade are open/close only.
</details>

<details>
<summary><b>Why does the seat heat show the last level I chose?</b></summary>

The car doesn't report seat heat, so Home Assistant remembers the last level
it sent (an "assumed state").
</details>

## 🧑‍💻 Development

```sh
uv venv && uv pip install homeassistant pytest-homeassistant-custom-component
.venv/bin/python -m pytest
```

`custom_components/geely/api/` is a dependency-light client with no Home
Assistant imports and can be used on its own.

## 🙏 Credits

The cloud protocol is an independent reimplementation based on the protocol
research in the MIT-licensed
[YossiKon/geely-connect](https://github.com/YossiKon/geely-connect) and
[nitaybz/geely-global-ha](https://github.com/nitaybz/geely-global-ha) projects.
See [ATTRIBUTION.md](ATTRIBUTION.md).

The EX5 photo used for the icon and map marker is a public-domain (CC0) image
from [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Geely_Galaxy_E5_003_(cropped).jpg),
with its number plate blurred.

---

<sub>This is a personal interoperability project. It is not affiliated with or
endorsed by Geely. Use the remote commands responsibly.</sub>

Released under the [MIT License](LICENSE).
