# AGENTS.md

A Home Assistant custom integration (`custom_components/fios_router/`) for the Verizon Fios CHR30A router, installed through HACS. Python 3.14, Home Assistant 2026.8.0 or newer, no runtime dependencies. It talks to the router's undocumented `/CRSP/*` JSON API, which [docs/API.md](docs/API.md) describes.

## Checks

Run these before every push. CI (`.github/workflows/`) is the full list: when it gains a job, run that too.

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest
```

CI also runs the suite on the oldest supported Home Assistant. Run it when you touch Home Assistant APIs, then go back to the pinned release:

```sh
.venv/bin/pip install pytest-homeassistant-custom-component==0.13.354
.venv/bin/pytest
.venv/bin/pip install -r requirements_test.txt
```

Hassfest, as CI runs it (needs Docker):

```sh
docker run --rm -v "$PWD":/github/workspace ghcr.io/home-assistant/hassfest
```

HACS validation runs only in CI. Lint and format checks (ruff, actionlint) are coming in [#4](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/4); until they land, match the surrounding code.

## The router belongs to the maintainer

The maintainer's CHR30A runs their household, and the router locks out its admin login after failed attempts.

- Every request you make goes to the fake router, `tests/fake_router.py` on `127.0.0.1`. You send nothing to `192.168.1.1`, `mynetworksettings.com` or any other real router, by test, script or hand.
- `scripts/live_check.py` is the maintainer's tool for the real router. Read it; leave running it to them.
- Hardware checks are the maintainer's job. Say in the PR exactly what needs checking on the router.

## Safety limits in the code

Each has a design record in [docs/adr/](docs/adr/README.md). Read the record before changing what it covers, and add one for a new decision that's hard to undo.

- One session, one login attempt: a rejected login stops and asks the user, never loops ([0002](docs/adr/0002-one-session-one-login-attempt.md)).
- Four writes, and the guard in `FiosClient.call()` that refuses any `updateRouterDetails` body but `{"action": 0}` stays ([0004](docs/adr/0004-factory-reset-unreachable.md)). A new write is the maintainer's decision; it comes with a fake-router handler, a test, and README and API.md updates.
- The Wi-Fi passphrase stops at the parser; diagnostics come from the snapshot and are redacted ([0005](docs/adr/0005-secrets-stop-at-the-parser.md)).
- `manifest.json` keeps `"requirements": []` ([0001](docs/adr/0001-own-client-no-dependencies.md)).

Test at the fake router's boundary: change its state, then assert on what it recorded (`router.calls`, `router.count(...)`) and on entity states ([0006](docs/adr/0006-https-fake-router.md)).

## Fixtures hold no real data

`tests/fixtures/` is public. New fixtures come from the maintainer: `live_check.py --dump` on the router, then `scripts/scrub.py`, then a read of the output. When you edit a fixture by hand, use the placeholders already there: MACs `02:00:00:00:xx:xx`, public addresses in `203.0.113.0/24` and `2001:db8::/32`, LAN clients `192.168.1.1xx`, names `device-N`, serial `TEST0000SERIAL`. Both of these print nothing on a clean tree:

```sh
grep -rEoh '([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}|\b([0-9]{1,3}\.){3}[0-9]{1,3}\b|\b2[0-9a-f]{3}:[0-9a-f:]+' tests/fixtures | sort -u | grep -vE '^(02:00:00:|192\.168\.|203\.0\.113\.|255\.|2001:db8:)'
grep -rlE '"(key|password|passphrase|wpaKey|presharedKey)"' tests/fixtures
```

## Docs

- Each safety and privacy claim in the README gets a test ([#3](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/3) closes the remaining gaps). A change to a claim or its test changes the other in the same PR.
- `docs/API.md` records the router's behavior as observed. Add what you learn about the API there.
- GitHub Pages publishes `docs/` as the project site. Between files in `docs/`, use relative links; to anything outside it, use a full `https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/...` link, because relative links out of `docs/` 404 on the site.
- Verizon and Fios appear only to describe compatibility.

## Commits, PRs and releases

- Branch from `main`. Changes reach `main` through PRs, and the maintainer merges them.
- Commit subjects are short and about the product. The body says what changed and why, and ends with a `Co-Authored-By:` trailer for the agent.
- A PR body says what changed, how it was tested (commands and results), and what couldn't be tested without the router. It ends with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
- A user-visible change adds a line to `CHANGELOG.md`.
- The version lives in `manifest.json` and as a `CHANGELOG.md` heading. Releases are a `v<version>` tag and a GitHub release, published only when the maintainer asks; #4 adds the release workflow and `docs/RELEASING.md`.
- How this workflow runs, and what the maintainer owns: [docs/HOW_IT_WAS_BUILT.md](docs/HOW_IT_WAS_BUILT.md).
