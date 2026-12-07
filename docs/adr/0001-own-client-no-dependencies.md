# Its own client, and no runtime dependencies

The integration talks to the router through a small client of its own, [`api.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/api.py), built on the `aiohttp` that Home Assistant already ships. [`manifest.json`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/manifest.json) declares `"requirements": []`.

## Context

Verizon publishes no API, SNMP or SSH for the CHR30A; it listens only on 80 and 443. Its admin web page reads and writes everything through an undocumented `/CRSP/*` JSON API, and that API is the only interface there is. No Python package speaks it. [API.md](../API.md) records how it behaves, as observed on a CHR30A running firmware 4.1.7.8822, and Verizon can change it with any pushed firmware update.

Home Assistant installs a custom integration's `requirements` with pip when it loads the integration, against its own pinned versions. Every entry there is code that runs inside the user's Home Assistant and has to keep installing cleanly across Home Assistant releases.

## Decision

- **Speak the admin page's own API.** Reads and writes go through `/CRSP/*`, and each write is the same request the admin page sends ([0004](0004-factory-reset-unreachable.md)).
- **One client module, HTTP only.** `FiosClient` in `api.py` owns the login, the session and the XSRF token ([0002](0002-one-session-one-login-attempt.md)), and returns raw JSON.
- **One pure parser.** [`models.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/models.py) turns raw responses into one immutable `Snapshot`, with no I/O. Entities read only the snapshot.
- **No runtime dependencies.** The client uses `aiohttp`; the config flow uses `voluptuous`. Both come with Home Assistant.

## Alternatives rejected

- **A separate client library on PyPI.** It's what Home Assistant asks of core integrations, but for one router model it adds a package to publish, version and keep in step with a firmware Verizon changes without notice. If the integration ever goes to Home Assistant core, `api.py` and `models.py` move into a library then, and the split above makes that a move, not a rewrite.
- **Scraping the admin web page.** The page gets its data from the same JSON calls, so scraping it would only add a layer that breaks.

## Consequences

- HACS installs the integration by copying one folder. Nothing is fetched from PyPI at startup, so there's no version conflict with Home Assistant's own packages.
- The client is this project's to maintain, and a firmware update can break it. `scripts/live_check.py` is how the maintainer checks a new firmware against the real router: one login, every read, no writes.
- `API.md` is the client's spec. A change to what the client sends changes `API.md` in the same PR.

## Pinned by

No test can pin a choice of architecture, but the tests run the client and the parser as they ship: every test drives the real client over HTTPS against the fake router ([0006](0006-https-fake-router.md)), and nothing in [`tests/`](https://github.com/Kombuchelada/ha-verizon-fios-router/tree/main/tests) patches `FiosClient`. For example:

- `test_config_flow_creates_entry` in [`tests/test_setup.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_setup.py): the client logs in, reads the serial and logs out.
- `test_port_links_and_speeds` in [`tests/test_sensors.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_sensors.py): the parser turns the `getPortConfig` fixture into link and speed entities.

The CI install is `pip install -r requirements_test.txt`, which brings Home Assistant and its test harness and nothing else. No test fails if someone adds a requirement to `manifest.json`: hassfest checks the manifest's shape, not its contents, so that one rests on review and [AGENTS.md](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/AGENTS.md).
