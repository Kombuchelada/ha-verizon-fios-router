"""The Fios router (Verizon CHR30A) integration."""

from __future__ import annotations

from typing import Any

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .const import DOMAIN
from .coordinator import FiosConfigEntry, FiosCoordinator, create_client
from .entity import known_elsewhere, router_device_fields

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.DEVICE_TRACKER,
    Platform.EVENT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: FiosConfigEntry) -> bool:
    coordinator = FiosCoordinator(hass, entry, create_client(hass, dict(entry.data)))
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        # Setup retries build a new client each time; don't leave this one's
        # session open on the router, which allows only ten.
        await coordinator.client.async_logout()
        raise
    entry.runtime_data = coordinator
    # Before the platforms, so the extenders' devices can name the router's as
    # the device they connect through.
    devices = dr.async_get(hass)
    router_device = devices.async_get_or_create(
        config_entry_id=entry.entry_id, **router_device_fields(coordinator)
    )
    coordinator.router_device_id = router_device.id

    async def _logout(_: Event) -> None:
        await coordinator.client.async_logout()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _logout))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _async_unlink_trackers_known_nowhere_else(hass, entry)
    _async_remove_empty_devices(hass, entry)
    return True


@callback
def _async_unlink_trackers_known_nowhere_else(hass: HomeAssistant, entry: FiosConfigEntry) -> None:
    """Take every tracker of this entry whose MAC no other integration knows off
    its device. Trackers the router lists again do this themselves on Home
    Assistant 2026.11 and newer; this also reaches the ones it no longer lists,
    which no setup creates again."""
    entities = er.async_get(hass)
    for tracker in er.async_entries_for_config_entry(entities, entry.entry_id):
        if tracker.domain != Platform.DEVICE_TRACKER or tracker.device_id is None:
            continue
        connection = (dr.CONNECTION_NETWORK_MAC, tracker.unique_id)
        if known_elsewhere(hass, entry.entry_id, connection):
            continue
        changes: dict[str, Any] = {"device_id": None}
        # A tracker turned off with its device would have no device to stay off
        # with, and Home Assistant 2026.12 would turn it back on. Keep it off,
        # as the user's choice, which they can undo.
        if tracker.disabled_by is er.RegistryEntryDisabler.DEVICE:
            changes["disabled_by"] = er.RegistryEntryDisabler.USER
        entities.async_update_entity(tracker.entity_id, **changes)


@callback
def _async_remove_empty_devices(hass: HomeAssistant, entry: FiosConfigEntry) -> None:
    """Drop this entry's devices that no entity is on, other than the router's and
    the extenders'. Home Assistant 2026.11 gave every tracker a device; a tracker
    keeps one now only while another integration knows its MAC."""
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if any(domain == DOMAIN for domain, _ in device.identifiers):
            continue
        if not er.async_entries_for_device(entities, device.id, include_disabled_entities=True):
            devices.async_remove_device(device.id)


async def async_unload_entry(hass: HomeAssistant, entry: FiosConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.client.async_logout()
    return unloaded
