# Test against an HTTPS fake router, not a mocked client

The tests run Home Assistant with the integration against [`tests/fake_router.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/fake_router.py): a small HTTPS server on `127.0.0.1` that enforces the router's login, cookie and XSRF rules and serves sanitized responses from a real CHR30A. Nothing mocks the client.

## Context

The code most likely to hurt a user is the session handling ([0002](0002-one-session-one-login-attempt.md)): a login loop locks the owner out of their router, and a wrong guess about which status means what turns a reboot into a reauth prompt. That code is all about HTTP: status codes, a cookie, a header, the order of calls.

The real router can't be used in tests. It locks out after failed logins, every write changes a live home network, and it's the maintainer's.

## Decision

- **A fake that behaves like the router.** It serves HTTPS with a self-signed certificate made for each test session. It checks Basic auth and counts `failedCount`, sets an `authToken` cookie, issues XSRF tokens from `/CreateXSRFToken`, and answers 401 without a session and 403 with a stale token. A read that needs a body answers 400 without one, and one unreadable TR-181 path fails the whole request, as on the router ([API.md](../API.md#tr-181)).
- **Real responses, scrubbed.** It serves [`tests/fixtures/`](https://github.com/Kombuchelada/ha-verizon-fios-router/tree/main/tests/fixtures), captured from a CHR30A and put through `scrub.py` ([0005](0005-secrets-stop-at-the-parser.md)). Writes change its state, so a switch reads back what it wrote.
- **It records what it receives.** Each request's method, path and body lands in `calls`, so tests assert on what the router saw: how many logins, which writes, which bodies. While `offline` is set it drops the connection before recording anything.
- **Tests change its state directly.** `expire_sessions()`, `rotate_xsrf()`, `offline`, `login_status_override`, `password`, and the served `data`.
- **The whole stack runs.** [`pytest-homeassistant-custom-component`](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component) starts a real Home Assistant; tests go from the config flow through the coordinator and the client to HTTPS.

## Alternatives rejected

- **Mocking `FiosClient`, or the HTTP responses.** The mock would stand in for exactly the code that needs testing: the login, cookie, XSRF and retry rules.
- **Replaying recorded responses in order.** A recording can't express state: a session that expires, a token that goes stale, a password that changes, a device that gets blocked.
- **The real router.** Never, for the reasons above.

## Consequences

- The fake is a statement of what the router is believed to do. If a firmware update changes the router, the fake is wrong in the same way the client is, and the tests stay green. `scripts/live_check.py`, run by the maintainer on the real router, is the check for that.
- Tests open real sockets on `127.0.0.1`.
- A new endpoint needs a fixture, and a handler if it takes a body or writes.
- The whole suite runs in seconds. CI runs it on the pinned Home Assistant release and on the oldest supported one ([`tests.yml`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/.github/workflows/tests.yml)).

## Pinned by

Each of the fake's rules is what a test leans on:

- 401 without a session: `test_expired_session_logs_in_again_once`.
- 403 with a stale token: `test_stale_xsrf_refreshes_token_without_logging_in`.
- A rejected login (401 for a wrong password): `test_password_changed_starts_reauth_and_stops`.
- A 503 at login while booting: `test_router_mid_boot_is_not_a_bad_password`.
- One bad TR-181 path failing the whole read: `test_tr181_failure_costs_only_the_port_counters`.
- Writes change what it serves, so a switch reads back what it wrote: `test_upnp_switch_round_trip`.
- A dropped connection while `offline`: `test_unreachable_router_goes_unavailable`.

All are in [`tests/test_setup.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_setup.py) and [`tests/test_controls.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_controls.py).
