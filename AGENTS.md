# AGENTS.md

A Home Assistant custom integration (`custom_components/fios_router/`) for the Verizon Fios CHR30A router, installed through HACS. Python 3.14, Home Assistant 2026.8.0 or newer, no runtime dependencies. It talks to the router's undocumented `/CRSP/*` JSON API, which [docs/API.md](docs/API.md) describes.

## Checks

Run these before every push. CI (`.github/workflows/`) is the full list: when it gains a job, run that too.

```sh
python3.14 -m venv .venv
.venv/bin/pip install -r requirements_test.txt -r requirements_lint.txt
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/ruff format --check .
actionlint
```

Ruff settings are in `pyproject.toml`, and `requirements_lint.txt` pins the version CI uses; `ruff format .` fixes formatting. [actionlint](https://github.com/rhysd/actionlint) checks `.github/workflows/`; CI pins its version in `lint.yml`.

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

HACS validation runs only in CI.

## The router belongs to the maintainer

The maintainer's CHR30A runs their household, and the router locks out its admin login after failed attempts.

- Every request you make goes to the fake router, `tests/fake_router.py` on `127.0.0.1`. You send nothing to `192.168.1.1`, `mynetworksettings.com` or any other real router, by test, script or hand.
- `scripts/live_check.py` is the maintainer's tool for the real router. Read it; leave running it to them.
- Hardware checks are the maintainer's job. Say in the PR exactly what needs checking on the router.

## Safety limits in the code

Before changing what one of these covers, read its design record in [docs/adr/](docs/adr/README.md). Add a record for a new decision that's hard to undo.

- Never retry a rejected login: code that logs in stops on `FiosAuthError` ([0002](docs/adr/0002-one-session-one-login-attempt.md)).
- Keep the `updateRouterDetails` guard in `FiosClient.call()`. Adding a write is the maintainer's decision ([0004](docs/adr/0004-factory-reset-unreachable.md)).
- Drop the Wi-Fi passphrase at the parser, and build diagnostics only from the redacted snapshot ([0005](docs/adr/0005-secrets-stop-at-the-parser.md)).
- Keep `"requirements": []` in `manifest.json` ([0001](docs/adr/0001-own-client-no-dependencies.md)).
- Test against the fake router: change its state, then assert on what it recorded (`router.calls`, `router.count(...)`) and on entity states. Never mock the client ([0006](docs/adr/0006-https-fake-router.md)).

## Fixtures hold no real data

`tests/fixtures/` is public. New fixtures come from the maintainer: `live_check.py --dump` on the router, then `scripts/scrub.py`, then a read of the output. When you edit a fixture by hand, use the placeholders already there: MACs `02:00:00:00:xx:xx`, public addresses in `203.0.113.0/24` and `2001:db8::/32`, LAN clients `192.168.1.1xx` (the router is `192.168.1.1`, its DHCP pool `192.168.1.2` to `192.168.1.254`), names `device-N`, serial `TEST0000SERIAL`. These print nothing on a clean tree: the first lists any other MAC or address, the second any key that `scrub.py`'s `DROP` removes.

```sh
grep -rEoh '([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}|\b([0-9]{1,3}\.){3}[0-9]{1,3}\b|\b2[0-9a-f]{3}:[0-9a-f:]+' tests/fixtures | sort -u | grep -vE '^(02:00:00:|192\.168\.1\.(1|2|254|1[0-9]{2})$|203\.0\.113\.|255\.|2001:db8:)'
drop=$(python3 -c 'import sys; sys.path.insert(0, "scripts"); from scrub import DROP; print("|".join(sorted(DROP)))')
grep -rlE "\"($drop)\"" tests/fixtures
```

## Docs

- Each safety and privacy claim in the README gets a test. A change to a claim or its test changes the other in the same PR.
- `docs/API.md` records the router's behavior as observed. Add what you learn about the API there.
- GitHub Pages builds the project site from `docs/`. `docs/adr/` and `docs/HOW_IT_WAS_BUILT.md` are read on GitHub: `docs/_config.yml` excludes them from the site. A page the site renders must not link out of `docs/` relatively, because that 404s on the site: link to code and other repo files with a full `https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/...` URL, and to other files in `docs/` relatively. A new file in `docs/` that shouldn't be on the site goes on that exclude list.
- Verizon and Fios appear only to describe compatibility.

## Commits, PRs and releases

- Branch from `main`. Changes reach `main` through PRs, and the maintainer merges them.
- A commit subject and a PR title start with the area they change, then a short summary: `Docs: …`, `Tests: …`, `CI: …`, `Pages: …`. The body says what changed and why, and ends with a `Co-Authored-By:` trailer for the agent.
- A PR body says what changed, how it was tested (commands and results), and what couldn't be tested without the router. It ends with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
- A change users would notice adds a line under `## [Unreleased]` in `CHANGELOG.md`; release notes come from there.
- Releases follow [docs/RELEASING.md](docs/RELEASING.md): a PR bumps the version and the changelog, and pushing a `v<version>` tag publishes. Never push a tag unless the maintainer asks: the tag is what publishes.
- Writing a spec issue: give it the shape in [docs/HOW_IT_WAS_BUILT.md](docs/HOW_IT_WAS_BUILT.md#1-a-spec-written-as-an-issue).
