# Changelog

All notable changes to the Verizon Fios Router integration are documented here. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the integration uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Each release's GitHub notes are taken from its section here, so add a section for the new
version before tagging it (see [docs/RELEASING.md](docs/RELEASING.md)).

## [Unreleased]

## [0.2.5] - 2026-12-28

### Fixed

- No more startup warning on Home Assistant 2026.12 and newer that the integration calls `DeviceInfo.keys()` or unpacks it, which 0.2.4 introduced and Home Assistant 2027.12 stops supporting. ([#38](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/38))

## [0.2.4] - 2026-12-18

### Fixed

- No more startup warning on Home Assistant 2026.12 and newer that the integration uses the deprecated alias `UNDEFINED`, which 0.2.3 introduced and Home Assistant 2027.12 removes. ([#34](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/34))
- Routers with mesh extenders: no more startup warning on Home Assistant 2026.9 and newer that the integration passes the deprecated `via_device` parameter, which Home Assistant 2027.8 removes. Each extender's device still shows it is connected via the router's device. ([#36](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/36))

## [0.2.3] - 2026-12-18

### Fixed

- Device trackers for clients the router no longer lists, for example ones removed in the router's admin page, now also leave the per-client devices Home Assistant 2026.11 gave them, and setup removes those devices. 0.2.2 left them, and the integration offers no way to delete them. On 2026.8 to 2026.10, a tracker whose MAC another integration knew now loses its device too once that integration's device is gone. A tracker you turned off by turning off its device stays off, now as disabled by you. As before, a tracker keeps its device while another integration knows its MAC, and any name or area you gave a removed device goes with it. ([#31](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/31))

## [0.2.2] - 2026-12-18

### Changed

- The integration is in the HACS default catalog: install it by searching **Verizon Fios Router** in HACS, or in **Settings → Marketplace** on Home Assistant 2026.11 and newer. Adding the repository as a custom repository is no longer needed. The install instructions in the README and on the project site say so, as the HACS reviewers suggested. ([hacs/default#15905](https://github.com/hacs/default/pull/15905))

### Fixed

- Device trackers on Home Assistant 2026.11 and newer: no more warning at startup that the integration "does not provide device info for its ScannerEntity device tracker", no device per connected client, and a new tracker is again enabled by default when another integration already knows its MAC, as on earlier versions. A tracker gets a device only for a MAC another integration knows. Setup removes the per-client devices 2026.11 created that no entity uses any more, and any name or area you gave one of those devices goes with it. Device automations built on one of those devices (a "device enters or leaves home" trigger, or a "device is home" condition) stop working: rebuild them on the tracker entity, which keeps its entity ID and state. ([#27](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/27))

## [0.2.1] - 2026-12-14

### Changed

- The extender **Speed test** button and its sensors appear only where the router says it can run extender speed tests. A CHR30A with three extenders on firmware 4.1.7.8826 says it can't, and its admin page has no such test, so the button only ever answered with an error there; the ones 0.2.0 made on such routers are removed. Discovery, backhaul, backhaul rate, status light and recovery after an extender loses power are now confirmed on three Ethernet-backhauled CHR30A-E extenders. ([#2](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/2))

### Fixed

- Setup and re-authentication declare the password field as a password explicitly. Home Assistant already showed it masked, because it masks any plain text field named "password"; the explicit field no longer depends on that. The HACS reviewers asked for it. ([#22](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/22))

## [0.2.0] - 2026-12-13

### Added

- A device for each mesh extender paired with the router, with **Connected**, **Backhaul** (Ethernet, coax or the Wi-Fi band), **Backhaul rate** and **Status light** entities, read from the router's existing details call, and a **Speed test** button with download, upload and latency sensors for the link to each extender. The speed test is the integration's fifth write; it runs only when pressed. Built from the admin page's code and not yet tested on extenders. ([#2](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/2), [#19](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/19))
- Setup recognizes a Fios CR1000A, which this integration doesn't support, and stops with a link to the integration that does. It checks before sending the password, so the CR1000A never receives it. ([#18](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/18))

## [0.1.1] - 2026-12-07

### Security

- The guard that keeps the router's factory reset unreachable now compares the exact request body and accepts only plain API paths. Before, `{"action": false}`, `{"action": 0.0}` and other spellings of the reboot path (a trailing `/`, a query string, a different case) got past it. Nothing in the integration sent any of these. ([#15](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/15))

### Added

- Releases are checked, tested and published by a GitHub Actions workflow when a version tag is pushed, with `fios_router.zip` attached for manual installs.
- `hacs.json` names the US as the integration's country, since Fios is sold only there. HACS needs this to list the integration in its default catalog.

## [0.1.0] - 2026-10-22

First public release.

- WAN state, public IPv4/IPv6, per-port link, speed, error and discard counters, WAN throughput and hourly/daily usage, active devices, last boot, firmware and firmware-upgrade-in-progress.
- Guest Wi-Fi, UPnP and per-device internet access switches; reboot button.
- `new_device` event and a device tracker per client.
- Config flow with reauth, adjustable poll interval, redacted diagnostics.
- Tested on the Verizon CHR30A, firmware 4.1.7.8822. Requires Home Assistant 2026.8.0 or newer.

[Unreleased]: https://github.com/Kombuchelada/ha-verizon-fios-router/compare/v0.2.5...HEAD
[0.2.5]: https://github.com/Kombuchelada/ha-verizon-fios-router/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/Kombuchelada/ha-verizon-fios-router/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/Kombuchelada/ha-verizon-fios-router/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/Kombuchelada/ha-verizon-fios-router/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/Kombuchelada/ha-verizon-fios-router/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/Kombuchelada/ha-verizon-fios-router/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/Kombuchelada/ha-verizon-fios-router/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Kombuchelada/ha-verizon-fios-router/releases/tag/v0.1.0
