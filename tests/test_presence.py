"""Device trackers and the new-device event."""

from __future__ import annotations

import copy

from homeassistant.const import STATE_HOME, STATE_NOT_HOME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

from custom_components.fios_router.const import DOMAIN

from . import tick
from .fake_router import FakeRouter

ONLINE_MAC = "02:00:00:00:00:06"  # device-1, wired, 192.168.1.101 in the fixture
OTHER_MAC = "02:00:00:00:00:07"  # device-2, also a client in the fixture
NEW_MAC = "02:00:00:00:AA:01"


def _tracker_id(hass: HomeAssistant, mac: str) -> str:
    return er.async_get(hass).async_get_entity_id("device_tracker", "fios_router", mac)


def _join(router: FakeRouter, mac: str, name: str) -> None:
    devices = router.data["/CRSP/getDeviceDetails"]["deviceList"]
    new = copy.deepcopy(devices[0])
    new.update(
        mac=mac,
        hostName=name,
        deviceName=name,
        status=1,
        ipv4Address="192.168.1.99",
        connectionType=8,
    )
    devices.append(new)


class _Announcements:
    """New-device event state changes from the moment this is created."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._events = async_capture_events(hass, "state_changed")

    def macs(self) -> list[str]:
        return [
            e.data["new_state"].attributes["mac"]
            for e in self._events
            if e.data["entity_id"] == "event.fios_router_new_device"
            and "mac" in e.data["new_state"].attributes
        ]


def _other_integration_knows(hass: HomeAssistant, mac: str) -> MockConfigEntry:
    """Another integration's device with this MAC, as a phone's own integration makes."""
    other = MockConfigEntry(domain="other_integration")
    other.add_to_hass(hass)
    dr.async_get(hass).async_get_or_create(
        config_entry_id=other.entry_id, connections={(dr.CONNECTION_NETWORK_MAC, mac)}
    )
    return other


async def test_tracker_is_enabled_and_has_a_device_only_when_another_integration_knows_the_mac(
    hass: HomeAssistant, entry: MockConfigEntry, router: FakeRouter
) -> None:
    _other_integration_knows(hass, ONLINE_MAC)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entities, devices = er.async_get(hass), dr.async_get(hass)

    known = entities.async_get(_tracker_id(hass, ONLINE_MAC))
    assert known.disabled_by is None
    device = devices.async_get(known.device_id)
    assert device.config_entry_id == entry.entry_id
    assert (dr.CONNECTION_NETWORK_MAC, dr.format_mac(ONLINE_MAC)) in device.connections

    unknown = entities.async_get(_tracker_id(hass, OTHER_MAC))
    assert unknown.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert unknown.device_id is None


async def test_setup_unlinks_trackers_no_other_integration_knows_and_removes_empty_devices(
    hass: HomeAssistant, entry: MockConfigEntry, router: FakeRouter
) -> None:
    """Home Assistant 2026.11 made a device per tracker. Setup unlinks every tracker
    whose MAC no other integration knows, listed by the router or not, then removes
    this entry's devices left without entities."""
    devices, entities = dr.async_get(hass), er.async_get(hass)
    # None of these MACs is a client of the fake router, so setup creates no tracker for them.
    empty, unknown, known = "02:00:00:00:EE:01", "02:00:00:00:EE:02", "02:00:00:00:EE:03"

    def fallback_device(mac: str) -> dr.DeviceEntry:
        return devices.async_get_or_create(
            config_entry_id=entry.entry_id, connections={(dr.CONNECTION_NETWORK_MAC, mac)}
        )

    def tracker(mac: str, device: dr.DeviceEntry) -> er.RegistryEntry:
        return entities.async_get_or_create(
            "device_tracker",
            DOMAIN,
            mac,
            config_entry=entry,
            device_id=device.id,
            disabled_by=er.RegistryEntryDisabler.USER,
        )

    stale = fallback_device(empty)
    unknown_device, known_device = fallback_device(unknown), fallback_device(known)
    unknown_tracker = tracker(unknown, unknown_device)
    known_tracker = tracker(known, known_device)
    other = _other_integration_knows(hass, known)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert devices.async_get(stale.id) is None
    assert entities.async_get(unknown_tracker.entity_id).device_id is None
    assert devices.async_get(unknown_device.id) is None
    # Disabled, so cleanup has to count disabled entities to keep this device.
    assert entities.async_get(known_tracker.entity_id).device_id == known_device.id
    assert all(
        entities.async_get(t.entity_id).disabled_by is er.RegistryEntryDisabler.USER
        for t in (unknown_tracker, known_tracker)
    )
    assert devices.async_get_device_by_identifier((DOMAIN, entry.unique_id), entry.entry_id)
    assert len(dr.async_entries_for_config_entry(devices, other.entry_id)) == 1


async def test_tracker_follows_router_status(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    registry = er.async_get(hass)
    entity_id = _tracker_id(hass, ONLINE_MAC)
    registry.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(entity_id)
    assert state.state == STATE_HOME
    assert state.attributes["ip"] == "192.168.1.101"
    assert state.attributes["connection"] == "ethernet"

    for d in router.data["/CRSP/getDeviceDetails"]["deviceList"]:
        if d["mac"] == ONLINE_MAC:
            d["status"] = 0
    await tick(hass, seconds=61)
    assert hass.states.get(entity_id).state == STATE_NOT_HOME


async def test_first_setup_announces_nothing(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    state = hass.states.get("event.fios_router_new_device")
    assert state is not None
    assert "mac" not in state.attributes


async def test_new_mac_fires_once_and_gets_a_tracker(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    announced = _Announcements(hass)
    _join(router, NEW_MAC, "stranger-phone")
    await tick(hass, seconds=61)
    await tick(hass, seconds=61)

    assert announced.macs() == [NEW_MAC]
    attrs = hass.states.get("event.fios_router_new_device").attributes
    assert attrs["event_type"] == "new_device"
    assert attrs["mac"] == NEW_MAC
    assert attrs["hostname"] == "stranger-phone"
    assert attrs["ip"] == "192.168.1.99"
    assert attrs["connection"] == "6 GHz"
    assert _tracker_id(hass, NEW_MAC) is not None


async def test_two_new_macs_fire_two_events(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    announced = _Announcements(hass)
    _join(router, NEW_MAC, "a")
    _join(router, "02:00:00:00:AA:02", "b")
    await tick(hass, seconds=61)
    assert announced.macs() == [NEW_MAC, "02:00:00:00:AA:02"]


async def test_restart_does_not_reannounce(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    _join(router, NEW_MAC, "stranger-phone")
    await tick(hass, seconds=61)
    await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()
    announced = _Announcements(hass)
    await tick(hass, seconds=61)
    assert announced.macs() == []


async def test_device_that_joined_while_down_is_announced_on_start(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    await hass.config_entries.async_unload(loaded.entry_id)
    _join(router, NEW_MAC, "arrived-overnight")
    await hass.config_entries.async_setup(loaded.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("event.fios_router_new_device").attributes.get("mac") == NEW_MAC
