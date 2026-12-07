# A separate HTTP session for the router, with certificate checks off on it alone

Each client gets its own `aiohttp` session, made for the router: certificate checking off, and a cookie jar that accepts a cookie from an IP address. Home Assistant's shared sessions are never used for the router, and nothing changes for any other integration.

## Context

The router serves HTTPS with a self-signed certificate, for both `192.168.1.1` and `mynetworksettings.com` ([API.md](../API.md)). No certificate authority vouches for it, so a verifying client refuses every request.

The login sets an `authToken` cookie on the router's address, which is usually a bare IP. `aiohttp`'s default cookie jar refuses cookies from IP addresses, and without that cookie every call after the login answers 401.

Home Assistant offers shared sessions (`async_get_clientsession`) that many integrations use at once. Their cookie jars are the default kind, and anything in them is shared with every other caller.

## Decision

[`create_client`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/coordinator.py) builds every client on a new session:

```python
async_create_clientsession(
    hass, verify_ssl=False, auto_cleanup=auto_cleanup, cookie_jar=CookieJar(unsafe=True)
)
```

- The session talks only to the host the user configured, through one `FiosClient`.
- The config entry's session is cleaned up with the entry. The config flow's short-lived session is made with `auto_cleanup=False` and detached as soon as the password check is done.
- Nothing in the integration calls `async_get_clientsession`.

## Alternatives rejected

- **Home Assistant's shared session without verification.** Its default cookie jar drops the router's cookie, and the admin session token would sit in a jar other integrations share.
- **Pinning the router's certificate on first use.** It would close the interception gap below, but needs a re-trust flow for whenever the router presents a new certificate, and more code on the login path. It stays open as a later improvement.

## Consequences

- Anyone who can intercept traffic between Home Assistant and the router on the LAN could read the admin password, which the login sends as HTTP Basic auth. The README's Security notes say so.
- Other integrations' certificate checks are untouched: this one only opts out on its own session.
- Each config entry holds one extra `aiohttp` session, which lives as long as the entry.

## Pinned by

The fake router ([0006](0006-https-fake-router.md)) generates a self-signed certificate for `127.0.0.1` each test session and sets its `authToken` cookie on that IP address, so every test that logs in depends on both settings. In [`tests/test_setup.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_setup.py):

- `test_config_flow_creates_entry`: the config flow's session logs in over the self-signed HTTPS, reads the serial with the cookie, and logs out.
- `test_failed_setup_logs_out`: the config entry's session logs in, and when setup fails it logs out with the same cookie.

Turning `verify_ssl` on fails both, and swapping in the default `CookieJar()` fails both; either break also makes every test that starts from a loaded entry error in setup. No test checks that the integration leaves Home Assistant's shared sessions alone; that rests on `create_client` being the only place a session is made.
