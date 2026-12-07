# Changelog

All notable changes to the Verizon Fios Router integration are documented here. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the integration uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Each release's GitHub notes are taken from its section here, so add a section for the new
version before tagging it (see [docs/RELEASING.md](docs/RELEASING.md)).

## [Unreleased]

### Added

- Releases are checked, tested and published by a GitHub Actions workflow when a version tag is pushed, with `fios_router.zip` attached for manual installs.

## [0.1.0] - 2026-10-22

First public release.

- WAN state, public IPv4/IPv6, per-port link, speed, error and discard counters, WAN throughput and hourly/daily usage, active devices, last boot, firmware and firmware-upgrade-in-progress.
- Guest Wi-Fi, UPnP and per-device internet access switches; reboot button.
- `new_device` event and a device tracker per client.
- Config flow with reauth, adjustable poll interval, redacted diagnostics.
- Tested on the Verizon CHR30A, firmware 4.1.7.8822. Requires Home Assistant 2026.8.0 or newer.

[Unreleased]: https://github.com/Kombuchelada/ha-verizon-fios-router/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Kombuchelada/ha-verizon-fios-router/releases/tag/v0.1.0
