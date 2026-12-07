# Hold one admin session, and never retry a rejected login

The integration logs in once and keeps that session alive by polling. A login the router rejects is never retried automatically: Home Assistant stops polling and asks the user for the password.

## Context

From [API.md](../API.md):

- The router allows 10 concurrent sessions (`getSystemSettings` `sessionMax`), and idle sessions expire after 600 s.
- Failed logins count toward a lockout (`banTime: 10`). `getLoginToken` reports the running `failedCount`.
- A 403 or 419 means only that the XSRF token is stale. A 401 means the session is gone.

The lockout is the dangerous part. An integration that retries a wrong password on every poll locks the owner out of their own router's admin page, and keeps doing it. A router that is rebooting answers the login with a 5xx, which says nothing about the password.

## Decision

In [`api.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/api.py):

- `FiosClient` holds one session. An `asyncio.Lock` sends calls one at a time, so two calls never race to log in.
- A 403 or 419 refreshes the XSRF token and nothing else.
- A 401 logs in again, at most once per call, and not at all if that call has just logged in.
- A login answered with a 4xx raises `FiosAuthError`, and nothing in the client retries it. Any other non-200 answer raises `FiosConnectionError`, as an unreachable router does.

Around the client:

- The [coordinator](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/coordinator.py) turns `FiosAuthError` into `ConfigEntryAuthFailed`, which stops polling and opens a reauth flow. Connection errors become `UpdateFailed`: entities go unavailable and polling carries on.
- The [config flow](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/config_flow.py) logs in once to check the password, reads the serial, and logs out, whatever the outcome.
- [`__init__.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/__init__.py) logs out on unload and on Home Assistant shutdown, and also when setup fails, because each setup retry builds a new client.
- The poll interval is 60 s by default, and the options allow 30 s to 3600 s. Up to 600 s, each poll comes before the router's idle timeout, so one session carries every poll. Above 600 s the session lapses between polls: each poll's first call answers 401 and the client logs in again, so the user who picks a long interval gets one login per poll, with the right password.

## Alternatives rejected

- **Log in for each poll and log out after.** That's a login a minute, around 1,440 a day, each one a chance to count against the lockout.
- **Retry a rejected login with backoff.** Every retry with the same wrong password counts toward the lockout. Backoff only slows the lockout down.
- **Treat every failed login as a bad password.** A router mid-boot answers 5xx. That would ask the user to re-enter a correct password after every reboot.

## Consequences

- At any poll interval up to 600 s, each configured router holds one of its ten admin sessions all the time. The README's Security notes say so.
- A poll is nine requests in a row, never in parallel.
- After a password change, once the router drops the old session, the integration makes one failed login and then waits for the user. A reboot shows as unavailable and recovers on its own.
- Adding a code path that logs in means keeping it to one attempt: a new caller of `async_login` handles `FiosAuthError` by stopping, not looping.

## Pinned by

In [`tests/test_setup.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_setup.py), each counting the logins the fake router saw:

- `test_polls_reuse_one_session`: three polls, one login.
- `test_expired_session_logs_in_again_once` and `test_stale_xsrf_refreshes_token_without_logging_in`: a 401 costs one login; a stale token costs none.
- `test_config_flow_wrong_password_tries_once`, `test_wrong_password_at_startup_never_retries` and `test_password_changed_starts_reauth_and_stops`: one rejected login, then nothing.
- `test_router_mid_boot_is_not_a_bad_password`: a 503 at login means unavailable, not reauth.
- `test_config_flow_creates_entry`, `test_failed_setup_logs_out` and `test_unload_logs_out`: no session left behind.

Turning `FiosAuthError` into `UpdateFailed` in the coordinator, so that polling retries the login, fails `test_password_changed_starts_reauth_and_stops` and `test_wrong_password_at_startup_never_retries`. `test_shutdown_logs_out` checks that stopping Home Assistant logs out exactly once ([#11](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/11)).
