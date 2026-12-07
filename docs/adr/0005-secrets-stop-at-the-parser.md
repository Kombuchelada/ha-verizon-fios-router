# The Wi-Fi passphrase stops at the parser, and diagnostics are redacted

The router sends the guest Wi-Fi passphrase with every guest Wi-Fi read. The parser drops it, so nothing the integration stores, shows or exports can contain it. Diagnostics carry only the parsed snapshot, with personal data redacted, and test fixtures go through `scrub.py`.

## Context

To know whether guest Wi-Fi is on, and which bands a write must name, the integration reads `getWifiDetailsByNetworkType` with `{"networkType": 1}` on every poll. The response includes the guest network's passphrase in `key` ([API.md](../API.md#reads)). The integration has no use for it.

Other responses carry the router's serial, its public addresses, and every client's MAC, IP address and hostname. Users attach diagnostics to public GitHub issues, and test fixtures are committed to a public repo.

## Decision

- **Parse, don't pass through.** [`models.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/models.py) turns raw responses into a frozen `Snapshot`. `parse_guest_wifi` keeps only whether guest Wi-Fi is on and which bands a write must name; no field anywhere in the snapshot holds a key. The raw responses are dropped at the end of each poll, and never logged or stored.
- **Diagnostics come from the snapshot.** [`diagnostics.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/diagnostics.py) dumps the parsed snapshot, never raw responses, and redacts the password, serial, public IPv4 and IPv6, delegated prefix, and every MAC, IP and device name.
- **The password isn't echoed.** When a login fails, the config flow shows the form again without the password in it.
- **Fixtures are scrubbed.** New fixtures come from `scripts/live_check.py --dump` on a real router, then [`scripts/scrub.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/scripts/scrub.py), which drops the Wi-Fi key and password fields (its `DROP` set), replaces MACs, names and serials with placeholders, and moves public addresses into documentation ranges.

## Alternatives rejected

- **Raw responses in diagnostics.** They'd be the most useful thing to have from an untested router model, and they'd carry the passphrase, the serial and every MAC in the house. The README asks owners of new models for diagnostics when setup works, `live_check.py`'s summary when it doesn't, and `scrub.py` before sharing any raw response.
- **Redacting `key` in diagnostics only.** That covers one exit. A future entity attribute, log line or feature that read the raw response would leak it again. Dropped at the parser, it never reaches anything downstream.

## Consequences

- No entity can show the guest passphrase, for a QR-code card say. Adding one would be a deliberate change to this decision.
- Diagnostics are meant to be posted as they are. Debug logs are a different matter: they can contain router addresses, and the README asks users to read them before posting.
- The admin password is still stored in the config entry, like any integration with a login, so it's in Home Assistant backups. The README says so.

## Pinned by

- `test_diagnostics_carry_no_secrets` in [`tests/test_sensors.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_sensors.py) puts a passphrase into every guest band on the fake router, polls, and checks the diagnostics contain none of the passphrase, the admin password, the serial, the public address or a MAC. Making the parser keep `key` fails it.
- `test_failed_flow_does_not_echo_the_password` in [`tests/test_setup.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_setup.py).
- `test_debug_log_carries_no_secrets` in [`tests/test_sensors.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_sensors.py): with a passphrase on the fake router and debug logging on, a poll and a re-login log neither the passphrase nor the admin password.
- [`tests/test_scrub.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_scrub.py) runs `scrub.py` on sample responses: `test_no_personal_data_survives`, `test_same_value_same_fake_across_files` and `test_public_addresses_land_in_documentation_ranges` ([#11](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/11)).
