# Attribution

The Geely cloud protocol in `custom_components/geely/api/` (request signing, the EU/APAC session
exchange, mTLS certificate provisioning, the vehicle-status field mappings and
charging logic) is an independent reimplementation based on the field
mappings and protocol research published in these MIT-licensed projects:

- **YossiKon/geely-connect** - https://github.com/YossiKon/geely-connect
  (c) 2026 Yossi Koncha. Source of the APAC region support (hosts, session
  exchange, certificate provisioning) and the live-verified charging logic.
- **nitaybz/geely-global-ha** - https://github.com/nitaybz/geely-global-ha
  (c) 2026 Nitay Ben-Zvi. Original protocol research and field mappings.

Both are distributed under the MIT License. No source files from those projects
are copied into this repository; the code here was written from their
documented protocol behaviour.

Neither those projects nor this one are affiliated with or endorsed by Geely.
Regional app identifiers are as embedded in the publicly distributed Geely
mobile application.
