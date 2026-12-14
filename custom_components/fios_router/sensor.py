"""Public addresses, port speeds and counters, WAN throughput and usage, clients, boot,
firmware, extender backhaul."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfDataRate, UnitOfInformation, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PORT_NAMES
from .coordinator import FiosConfigEntry, FiosCoordinator, RouterState
from .entity import FiosEntity, FiosExtenderEntity, async_add_per_mac
from .models import STATUS_LIGHT, Extender, SpeedTestResult

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class FiosSensorDescription(SensorEntityDescription):
    value: Callable[[RouterState], Any]
    attrs: Callable[[RouterState], dict[str, Any]] | None = None


def _port(state: RouterState, port: str):
    return state.snapshot.ports.get(port)


def _port_sensors(port: str) -> tuple[FiosSensorDescription, ...]:
    name = PORT_NAMES[port]
    return (
        FiosSensorDescription(
            key=f"{port}_speed",
            name=f"{name} speed",
            device_class=SensorDeviceClass.DATA_RATE,
            native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
            entity_category=EntityCategory.DIAGNOSTIC,
            # Unplugged reads 0, not unknown, so a link that drops shows in history.
            value=lambda s, p=port: (_port(s, p).speed_mbps or 0) if _port(s, p) else None,
        ),
        FiosSensorDescription(
            key=f"{port}_errors",
            name=f"{name} errors",
            state_class=SensorStateClass.TOTAL_INCREASING,
            entity_category=EntityCategory.DIAGNOSTIC,
            icon="mdi:alert-circle-outline",
            value=lambda s, p=port: _port(s, p).errors if _port(s, p) else None,
        ),
        FiosSensorDescription(
            key=f"{port}_discards",
            name=f"{name} discards",
            state_class=SensorStateClass.TOTAL_INCREASING,
            entity_category=EntityCategory.DIAGNOSTIC,
            icon="mdi:delete-alert-outline",
            value=lambda s, p=port: _port(s, p).discards if _port(s, p) else None,
        ),
    )


def _wan_bytes(key: str, name: str) -> FiosSensorDescription:
    return FiosSensorDescription(
        key=f"wan_{key}",
        name=name,
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.BYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIGABYTES,
        suggested_display_precision=2,
        value=lambda s, k=key: s.snapshot.wan_bytes.get(k),
    )


DESCRIPTIONS = (
    FiosSensorDescription(
        key="public_ipv4",
        name="Public IPv4",
        icon="mdi:ip-network",
        value=lambda s: s.snapshot.public_ipv4,
    ),
    FiosSensorDescription(
        key="public_ipv6",
        name="Public IPv6",
        icon="mdi:ip-network",
        value=lambda s: s.snapshot.public_ipv6,
        attrs=lambda s: {"delegated_prefix": s.snapshot.delegated_prefix},
    ),
    FiosSensorDescription(
        key="wan_download_rate",
        name="WAN download",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: s.download_mbps,
    ),
    FiosSensorDescription(
        key="wan_upload_rate",
        name="WAN upload",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: s.upload_mbps,
    ),
    _wan_bytes("downloaded_hour", "WAN downloaded last hour"),
    _wan_bytes("uploaded_hour", "WAN uploaded last hour"),
    _wan_bytes("downloaded_day", "WAN downloaded last day"),
    _wan_bytes("uploaded_day", "WAN uploaded last day"),
    FiosSensorDescription(
        key="active_devices",
        name="Active devices",
        icon="mdi:devices",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: s.snapshot.connected_clients,
    ),
    FiosSensorDescription(
        key="last_boot",
        name="Last boot",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda s: s.last_boot,
    ),
    FiosSensorDescription(
        key="firmware",
        name="Firmware",
        icon="mdi:chip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda s: s.snapshot.firmware,
    ),
    *(d for p in PORT_NAMES for d in _port_sensors(p)),
)


@dataclass(frozen=True, kw_only=True)
class ExtenderSensorDescription(SensorEntityDescription):
    value: Callable[[Extender], str | int | None]


EXTENDER_DESCRIPTIONS = (
    ExtenderSensorDescription(
        key="backhaul",
        name="Backhaul",
        icon="mdi:lan-connect",
        value=lambda e: e.backhaul,
    ),
    ExtenderSensorDescription(
        key="backhaul_rate",
        name="Backhaul rate",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        # Disconnected reads 0, as an unplugged port does.
        value=lambda e: e.backhaul_mbps,
    ),
    ExtenderSensorDescription(
        key="status_light",
        name="Status light",
        translation_key="status_light",  # state names only
        device_class=SensorDeviceClass.ENUM,
        options=sorted(set(STATUS_LIGHT.values())),
        icon="mdi:led-on",
        value=lambda e: e.status_light,
    ),
)


@dataclass(frozen=True, kw_only=True)
class SpeedTestSensorDescription(SensorEntityDescription):
    value: Callable[[SpeedTestResult], float]


SPEED_TEST_DESCRIPTIONS = (
    SpeedTestSensorDescription(
        key="speed_test_download",
        name="Speed test download",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        value=lambda r: r.download_mbps,
    ),
    SpeedTestSensorDescription(
        key="speed_test_upload",
        name="Speed test upload",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEGABITS_PER_SECOND,
        value=lambda r: r.upload_mbps,
    ),
    SpeedTestSensorDescription(
        key="speed_test_latency",
        name="Speed test latency",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        value=lambda r: r.latency_ms,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: FiosConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    speed_tests = entry.runtime_data.speed_tests
    async_add_entities(FiosSensor(entry.runtime_data, d) for d in DESCRIPTIONS)
    async_add_per_mac(
        entry,
        async_add_entities,
        lambda s: s.extenders,
        lambda c, mac: (ExtenderSensor(c, mac, d) for d in EXTENDER_DESCRIPTIONS),
    )
    async_add_per_mac(
        entry,
        async_add_entities,
        lambda s: s.extenders if speed_tests.supported else (),
        lambda c, mac: (SpeedTestSensor(c, mac, d) for d in SPEED_TEST_DESCRIPTIONS),
    )


class FiosSensor(FiosEntity, SensorEntity):
    entity_description: FiosSensorDescription

    def __init__(self, coordinator: FiosCoordinator, description: FiosSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | int | float | datetime | None:
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs is None:
            return None
        return self.entity_description.attrs(self.coordinator.data)


class ExtenderSensor(FiosExtenderEntity, SensorEntity):
    entity_description: ExtenderSensorDescription

    def __init__(
        self, coordinator: FiosCoordinator, mac: str, description: ExtenderSensorDescription
    ) -> None:
        super().__init__(coordinator, mac, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | int | None:
        ext = self.extender
        return self.entity_description.value(ext) if ext else None


class SpeedTestSensor(FiosExtenderEntity, SensorEntity):
    """The last finished speed test to this extender; unknown until one has run."""

    entity_description: SpeedTestSensorDescription

    def __init__(
        self, coordinator: FiosCoordinator, mac: str, description: SpeedTestSensorDescription
    ) -> None:
        super().__init__(coordinator, mac, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        result = self.coordinator.speed_tests.results.get(self._mac)
        return self.entity_description.value(result) if result else None
