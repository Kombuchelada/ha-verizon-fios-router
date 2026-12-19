# Trackers set their device through attributes, and setup unlinks the ones no other integration knows and removes empty per-client devices

A tracker sets `_attr_device_info` and `_attr_entity_registry_enabled_default` in its constructor: a device with the client's MAC, and enabled, only when another integration already has a device with that MAC; otherwise an empty `DeviceInfo()`, and disabled. After its platforms are set up, the integration takes every tracker of its own whose MAC no other integration knows off its device, then deletes its own devices that carry no `fios_router` identifier and have no entity, disabled ones included. It does both on every Home Assistant version.

## Context

Up to Home Assistant 2026.10, `ScannerEntity.device_info` is final and returns `None`, and the entity decides for itself: it links a tracker to a device of ours, and enables it, when some device already has its MAC. The tracker can't influence either.

2026.11 removed that logic. A tracker that gives no device info gets a fallback device with its MAC (one per client the router knows: 40 on the maintainer's), every tracker starts disabled, and the log warns at startup that the integration "does not provide device info for its ScannerEntity device tracker", to stop working in 2027.11 ([#27](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/27)). Those fallback devices stay in the registry after the tracker stops asking for them.

The integration supports 2026.8.0 and newer, so one tracker class has to behave on both sides of that change.

## Decision

- **Attributes, not a property.** 2026.11 and newer read `_attr_device_info` and `_attr_entity_registry_enabled_default`; 2026.10 and older ignore both, because their own `device_info` and `entity_registry_enabled_default` properties don't read them. So the same class leaves older versions on their own logic and gives newer ones the answer they ask for.
- **"Another integration knows the MAC"** means a device with that MAC connection whose config entry isn't ours. On 2026.11 our own fallback device has the MAC too, so counting it, as 2026.10 does, would enable every tracker. It's decided in the constructor, which has `hass` and the config entry, because `async_prepare_to_add_to_hass` doesn't exist in 2026.8.
- **Setup unlinks every tracker of this entry whose MAC no other integration knows**, in [`__init__.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/custom_components/fios_router/__init__.py), with the same test as the constructor. 2026.11 and newer unlink a tracker when they create it again, but only the router's listed clients get theirs created again; this step reaches the rest ([#31](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/31)). It changes only the tracker's device, with one exception: a tracker disabled along with its device (`disabled_by` `device`) becomes disabled by the user. With no device, 2026.12 would re-derive that and enable it, at the unlink or at its next start; as the user's choice, it stays off and the user can turn it on.
- **Setup then removes this entry's empty per-client devices**, in the same file: a device of this config entry with no entity on it, enabled or disabled, and no `(fios_router, …)` identifier. After the unlink step, that is every fallback device whose MAC no other integration knows. Another integration's device is never touched.
- **The identifier check stays although nothing reaches it.** The router's and extenders' devices carry a `(fios_router, …)` identifier and always have entities, so no test can take it away and see a failure. It stays because a delete can't be undone, and a router or extender device that ever ends up with no entities shouldn't be deleted by cleanup.
- **Unlinking and cleanup run on every version.** On 2026.8 to 2026.10 such devices rarely arise, and running both there lets the pinned test release prove them.

## Alternatives rejected

- **Overriding the `device_info` property.** On 2026.10 and older a tracker with device info counts as enabled by default, so every tracker would come up enabled there.
- **Running cleanup only on 2026.11 and newer.** pytest runs 2026.10.2 and 2026.8.0, so no test would reach the cleanup at all. And a version check is one more branch to get wrong.
- **Removing devices that still have an entity.** An entity on a device, even a disabled one, is something the user can see and may have configured. Removing the device would unlink it and lose its area.
- **Leaving the fallback devices.** Each user on 2026.11 or newer would keep a device per client that nothing uses, and couldn't delete them: the integration offers no device removal.
- **Unlinking only the trackers created again at setup**, as 0.2.2 did. A client the router no longer lists kept its fallback device for good, with no way for the user to delete it. The maintainer chose to check every tracker on 2026-12-18 ([#31](https://github.com/Kombuchelada/ha-verizon-fios-router/issues/31)).
- **A listener that enables a tracker when its MAC turns up later**, as 2026.8 to 2026.10 do. HA 2026.12 removed that listener upstream, and what it saves the user is one click on the tracker. The maintainer decided against adding it back on 2026-12-18 (open question 1 on [PR #28](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/28), answer A).

## Consequences

- A device that cleanup deletes takes the name and area the user gave it, and can't be brought back. The changelog says so.
- A tracker for a client the router no longer lists is unlinked too, so its fallback device goes, unless another integration knows its MAC: then the tracker keeps its device, listed or not. The router lists offline clients, so a client leaves the list only when the router forgets it, for example after it is removed in the router's admin page.
- On 2026.11 and newer, the decision is made when the tracker is first registered. A tracker created before another integration knew its MAC stays disabled until the user enables it. 2026.8 to 2026.10 enabled it when the MAC turned up. The maintainer accepted this on 2026-12-18 rather than add the listener back (see Alternatives rejected).
- On 2026.10 and older, Home Assistant links a tracker to a device of ours whenever any device has its MAC, our own included, so a tracker stayed linked after the other integration's device went. Setup now unlinks it and cleanup removes the device, as on 2026.11 and newer; the tracker stays enabled.
- On 2026.10 and older, a linked tracker the user disables is re-registered without a device on reload, so its device is left empty. Cleanup now deletes it; before, it lingered.

## Pinned by

Both tests are in [`tests/test_presence.py`](https://github.com/Kombuchelada/ha-verizon-fios-router/blob/main/tests/test_presence.py) and run on 2026.10.2 and 2026.8.0.

- `test_tracker_is_enabled_and_has_a_device_only_when_another_integration_knows_the_mac`: only the tracker whose MAC another integration knows is enabled and on a device of ours. Overriding the `device_info` property fails it: device-2's tracker comes up enabled.
- `test_setup_unlinks_trackers_no_other_integration_knows_and_removes_empty_devices`: on connection-only devices of this entry, an empty device goes. Trackers whose MAC no other integration knows lose their device and the device goes: a listed client's (enabled, which 2026.10 and older would leave on its device), an unlisted user-disabled one, and an unlisted one disabled with its device, which ends up disabled by the user. An unlisted user-disabled tracker whose MAC another integration knows keeps its device. The other `disabled_by` values don't change, and the router's device and the other integration's device stay. Leaving out the unlink, unlinking trackers whose MAC another integration knows, keeping `device` as the disabler, removing the cleanup, running it over every config entry, or leaving out disabled entities (`include_disabled_entities=False`) each fails it.

pytest can't reach the 2026.11 and newer side of the first decision: on the releases it runs, the attributes are ignored. [PR #28](https://github.com/Kombuchelada/ha-verizon-fios-router/pull/28) records a run on a real Home Assistant 2026.12.2 against the fake router, which checks the warning is gone, only the known MAC's tracker is enabled and on a device, and the other trackers have none.
