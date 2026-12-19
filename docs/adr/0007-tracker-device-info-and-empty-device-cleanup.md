# Trackers set their device through attributes, and setup removes empty per-client devices

A tracker sets `_attr_device_info` and `_attr_entity_registry_enabled_default` in its constructor: a device with the client's MAC, and enabled, only when another integration already has a device with that MAC; otherwise an empty `DeviceInfo()`, and disabled. After its platforms are set up, the integration deletes its own devices that carry no `fios_router` identifier and have no entity, disabled ones included. It does this on every Home Assistant version.

## Context

Up to Home Assistant 2026.10, `ScannerEntity.device_info` is final and returns `None`, and the entity decides for itself: it links a tracker to a device of ours, and enables it, when some device already has its MAC. The tracker can't influence either.

2026.11 removed that logic. A tracker that gives no device info gets a fallback device with its MAC (one per client the router knows: 40 on the maintainer's), every tracker starts disabled, and the log warns at startup that the integration "does not provide device info for its ScannerEntity device tracker", to stop working in 2027.11 ([#27](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/27)). Those fallback devices stay in the registry after the tracker stops asking for them.

The integration supports 2026.8.0 and newer, so one tracker class has to behave on both sides of that change.

## Decision

- **Attributes, not a property.** 2026.11 and newer read `_attr_device_info` and `_attr_entity_registry_enabled_default`; 2026.10 and older ignore both, because their own `device_info` and `entity_registry_enabled_default` properties don't read them. So the same class leaves older versions on their own logic and gives newer ones the answer they ask for.
- **"Another integration knows the MAC"** means a device with that MAC connection whose config entry isn't ours. On 2026.11 our own fallback device has the MAC too, so counting it, as 2026.10 does, would enable every tracker. It's decided in the constructor, which has `hass` and the config entry, because `async_prepare_to_add_to_hass` doesn't exist in 2026.8.
- **Setup removes this entry's empty per-client devices**, in [`__init__.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/__init__.py): a device of this config entry with no entity on it, enabled or disabled, and no `(fios_router, …)` identifier. On 2026.11 and newer, re-registering a tracker with no device unlinks it from the fallback device, so by the time cleanup runs those devices are empty. Another integration's device is never touched.
- **The identifier check stays although nothing reaches it.** The router's and extenders' devices carry a `(fios_router, …)` identifier and always have entities, so no test can take it away and see a failure. It stays because a delete can't be undone, and a router or extender device that ever ends up with no entities shouldn't be deleted by cleanup.
- **Cleanup runs on every version.** On 2026.8 to 2026.10 such devices rarely arise, and running it there lets the pinned test release prove it.

## Alternatives rejected

- **Overriding the `device_info` property.** On 2026.10 and older a tracker with device info counts as enabled by default, so every tracker would come up enabled there.
- **Running cleanup only on 2026.11 and newer.** pytest runs 2026.10.2 and 2026.8.0, so no test would reach the cleanup at all. And a version check is one more branch to get wrong.
- **Removing devices that still have an entity.** An entity on a device, even a disabled one, is something the user can see and may have configured. Removing the device would unlink it and lose its area.
- **Leaving the fallback devices.** Each user on 2026.11 or newer would keep a device per client that nothing uses, and couldn't delete them: the integration offers no device removal.

## Consequences

- A device that cleanup deletes takes the name and area the user gave it, and can't be brought back. The changelog says so.
- Cleanup empties only devices whose tracker is created again on this setup. A tracker for a client the router no longer lists isn't created, so it stays on its fallback device, and that device stays.
- On 2026.11 and newer, the decision is made when the tracker is first registered. A tracker created before another integration knew its MAC stays disabled until the user enables it. 2026.8 to 2026.10 enabled it when the MAC turned up.
- On 2026.10 and older, a tracker stays linked once linked, even after the other integration's device goes, because our own device now counts. On 2026.11 and newer it loses its device on the next setup, and cleanup removes the device.
- On 2026.10 and older, a linked tracker the user disables is re-registered without a device on reload, so its device is left empty. Cleanup now deletes it; before, it lingered.

## Pinned by

Both tests are in [`tests/test_presence.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_presence.py) and run on 2026.10.2 and 2026.8.0.

- `test_tracker_is_enabled_and_has_a_device_only_when_another_integration_knows_the_mac`: only the tracker whose MAC another integration knows is enabled and on a device of ours. Overriding the `device_info` property fails it: device-2's tracker comes up enabled.
- `test_setup_removes_this_entrys_devices_without_entities`: an empty connection-only device of this entry goes, one whose only entity is a user-disabled tracker stays, and the router's device and another integration's device stay. Removing the cleanup, running it over every config entry, or leaving out disabled entities (`include_disabled_entities=False`) each fails it.

pytest can't reach the 2026.11 and newer side of the first decision: on the releases it runs, the attributes are ignored. [PR #28](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/28) records a run on a real Home Assistant 2026.12.2 against the fake router, which checks the warning is gone, only the known MAC's tracker is enabled and on a device, and the other trackers have none.
