"""Base entities: the router's, and one device per mesh extender, linked to it."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FiosConfigEntry, FiosCoordinator
from .models import Extender, Snapshot


@callback
def async_add_per_mac(
    entry: FiosConfigEntry,
    add: Callable[[Iterable[Entity]], None],
    macs: Callable[[Snapshot], Iterable[str]],
    factory: Callable[[FiosCoordinator, str], Iterable[Entity]],
) -> None:
    """Entities per MAC, now and for every MAC that appears later."""
    coordinator = entry.runtime_data
    added: set[str] = set()

    @callback
    def _add_new() -> None:
        new = [m for m in macs(coordinator.data.snapshot) if m not in added]
        added.update(new)
        add(e for mac in new for e in factory(coordinator, mac))

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


@callback
def async_add_per_client(
    entry: FiosConfigEntry,
    add: Callable[[Iterable[Entity]], None],
    factory: Callable[[FiosCoordinator, str], Entity],
) -> None:
    """One entity per client MAC, now and for every MAC that appears later."""
    async_add_per_mac(entry, add, lambda s: s.clients, lambda c, mac: (factory(c, mac),))


def known_elsewhere(hass: HomeAssistant, entry_id: str, connection: tuple[str, str]) -> bool:
    """Whether another config entry has a device with this connection."""
    devices = dr.async_get(hass).async_get_devices(connections={connection})
    return any(d.config_entry_id != entry_id for d in devices)


def client_name(coordinator: FiosCoordinator, mac: str) -> str:
    client = coordinator.data.snapshot.clients.get(mac)
    return client.name if client else mac


def router_device_fields(coordinator: FiosCoordinator) -> dict[str, Any]:
    """The router's device, as setup registers it and its entities name it. A
    dict, because setup unpacks it: Home Assistant 2026.12 deprecates unpacking
    a DeviceInfo, and 2026.8 has no DeviceInfo.as_dict()."""
    snap = coordinator.data.snapshot
    return {
        "identifiers": {(DOMAIN, snap.serial)},
        "manufacturer": "Verizon",
        "model": snap.model,
        "name": "Fios router",
        "serial_number": snap.serial,
        "sw_version": snap.firmware,
        "hw_version": snap.hardware,
        "configuration_url": coordinator.client.base_url,
    }


class FiosEntity(CoordinatorEntity[FiosCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: FiosCoordinator, key: str) -> None:
        super().__init__(coordinator)
        snap = coordinator.data.snapshot
        self._attr_unique_id = f"{snap.serial}_{key}"
        self._attr_device_info = DeviceInfo(**router_device_fields(coordinator))


class FiosExtenderEntity(CoordinatorEntity[FiosCoordinator]):
    """An entity of one mesh extender, unavailable while the router doesn't list it."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: FiosCoordinator, mac: str, key: str) -> None:
        super().__init__(coordinator)
        self._mac = mac
        snap = coordinator.data.snapshot
        ext = snap.extenders[mac]
        ident = f"extender_{mac.replace(':', '').lower()}"
        self._attr_unique_id = f"{snap.serial}_{ident}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, ident)},
            manufacturer="Verizon",
            model=ext.model or None,
            name=ext.name,
            serial_number=ext.serial or None,
            sw_version=ext.firmware or None,
            hw_version=ext.hardware or None,
            via_device_id=coordinator.router_device_id,
        )

    @property
    def extender(self) -> Extender | None:
        return self.coordinator.data.snapshot.extenders.get(self._mac)

    @property
    def available(self) -> bool:
        return super().available and self.extender is not None
