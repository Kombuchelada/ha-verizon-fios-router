# Five writes, and the factory reset is unreachable

The integration writes exactly five things: guest Wi-Fi on/off, UPnP on/off, one device's internet block, reboot, and starting a speed test to a mesh extender (added in [#19](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/19)). The reboot shares its endpoint with the factory reset, so the client refuses any body on that path except the reboot's.

## Context

The router's API has no separate reboot call. `POST /CRSP/updateRouterDetails` takes an `action`: 0 reboots, 1 restores factory defaults, and 2 restores them keeping the admin password ([API.md](../API.md#dangerous-endpoints)). A factory reset wipes the owner's Wi-Fi networks, passwords and settings, and nobody can undo it from Home Assistant.

The same API also uploads firmware, restores backups, and changes Wi-Fi radios and passwords, port forwarding, DNS and DHCP. Any of these, sent by mistake from an automation, can take a household offline.

## Decision

- **Five writes, each the same request the admin page sends.** They're the only write methods on `FiosClient` in [`api.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/api.py): `set_guest_wifi`, `set_upnp`, `set_blocked`, `reboot` and `start_node_speed_test`. The speed test changes no setting, but it loads an extender's backhaul while it runs, so only a button press starts one.
- **A guard in the path every read and write takes.** `FiosClient.call()` checks the request before it sends anything:

  ```python
  if not PLAIN_PATH.fullmatch(path):
      raise ValueError(f"refusing {path!r}: not a plain API path")
  if path.casefold() == REBOOT_PATH.casefold() and json.dumps(body) != REBOOT_BODY:
      raise ValueError(f"refusing {path} with {body!r}: only action 0 is a reboot")
  ```

  A typo, a new helper or a future refactor that sends any other body to that path raises before a byte leaves Home Assistant. It compares the JSON bytes, because `False` and `0.0` equal `0` in Python but not on the wire, and it accepts only plain paths, so a trailing `/`, a query, dot segments, escapes or another case can't slip past. The first version compared with `==` on the exact path and missed all of those ([#14](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/14), fixed in [#15](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/15)).
- **Polling only reads.** The coordinator calls read methods only.
- **The fake router agrees, loosely.** Its handler for `updateRouterDetails` in [`tests/fake_router.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/fake_router.py) asserts the body is `{"action": 0}`. That assert runs inside the fake's aiohttp handler, so another body gets a 500, which the client raises as `FiosApiError`: a test that expects an error would still pass. The client's guard is what refuses other bodies, and `test_client_refuses_any_other_router_details_body` pins it (below).

## Alternatives rejected

- **Trusting `reboot()` to send `{"action": 0}`.** It does, but the danger is the next piece of code that sends something else to the same path. The guard costs one line.
- **Leaving reboot out.** That would remove the endpoint from the client entirely, at the cost of a feature. The guard keeps the reboot and fences off the rest.
- **A general "update router setting" method.** It would make every setting in the API one argument away.

## Consequences

- Nothing in Home Assistant can factory-reset the router through this integration. No entity or service reaches `action` 1 or 2, and new code that tried would hit the guard.
- The README's "What it never calls" lists the five writes and the endpoints left out. A new write is a deliberate change: a client method, a handler in the fake router, a test in [`tests/test_controls.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_controls.py), and the README and API.md updated in the same PR.
- The reboot button ignores a dropped connection, because the router may go down before it answers, and reports any other refusal as an error.

## Pinned by

In [`tests/test_controls.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_controls.py):

- `test_client_refuses_any_other_router_details_body`: one row per body or path spelling that must be refused (`action` 1 and 2, `False`, `0.0`, an extra key, a trailing `/`, a query, `//`, dot segments, an escape, another case). Each raises `ValueError` and the fake router records no write. Removing the guard fails it.
- `test_reboot_sends_only_a_reboot`: the button sends exactly `{"action": 0}`, once.
- `test_polling_never_writes`: three polls, no write call.
- `test_upnp_switch_round_trip`, `test_guest_wifi_with_son_writes_only_the_son_band`, `test_guest_wifi_without_son_writes_every_band`, `test_internet_access_switch_blocks_one_device` and `test_extender_speed_test_reports_only_a_finished_result`: each write's exact body.
- `test_no_speed_test_where_the_router_cannot_run_one`: with `getSpeedTestMode` 0 the button raises and nothing is written.
