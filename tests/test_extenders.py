"""Mesh extenders: one device each, from getRouterDetails' extenderInfoList."""

from __future__ import annotations

import logging

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import tick
from .fake_router import FakeRouter, extender_info


def _extenders(router: FakeRouter) -> list[dict]:
    return router.data["/CRSP/getRouterDetails"].setdefault("extenderInfoList", [])


def _device(hass: HomeAssistant, entity_id: str) -> dr.DeviceEntry:
    entity = er.async_get(hass).async_get(entity_id)
    return dr.async_get(hass).async_get(entity.device_id)


def _state(hass: HomeAssistant, entity_id: str) -> str:
    return hass.states.get(entity_id).state


async def test_extender_backhaul(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    router: FakeRouter,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _extenders(router).extend(
        [
            extender_info(50),  # 6 GHz Wi-Fi at 2.4 Gbps
            extender_info(51, backhaulType="Ethernet", bitRate=1.0),
        ]
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert _state(hass, "binary_sensor.device_50_connected") == STATE_ON
    assert _state(hass, "sensor.device_50_backhaul") == "6 GHz"
    assert _state(hass, "sensor.device_50_backhaul_rate") == "2400"
    assert _state(hass, "sensor.device_51_backhaul") == "ethernet"
    assert _state(hass, "sensor.device_51_backhaul_rate") == "1000"
    assert _state(hass, "sensor.device_50_status_light") == "normal"

    ext = _device(hass, "sensor.device_50_backhaul")
    assert (ext.name, ext.model, ext.sw_version) == ("device-50", "CHR30A-E", "4.1.7.8822")
    assert ext.via_device_id == _device(hass, "binary_sensor.fios_router_wan").id
    assert _device(hass, "sensor.device_51_backhaul").id != ext.id
    # Home Assistant 2027.8 drops the `via_device` parameter it warns about.
    assert not [
        r for r in caplog.records if r.levelno >= logging.WARNING and "via_device" in r.message
    ]

    # The admin page shows a backhaul of "None" as Disconnected.
    _extenders(router)[0].update(backhaulType="None", ledStatus="Hard Blink Yellow")
    for key in ("phyRate", "wifiAlias", "wifiStandard", "wifiChannel", "wifiChannelWidth"):
        del _extenders(router)[0][key]
    await tick(hass, seconds=61)
    assert _state(hass, "binary_sensor.device_50_connected") == STATE_OFF
    assert _state(hass, "sensor.device_50_backhaul") == "none"
    assert _state(hass, "sensor.device_50_backhaul_rate") == "0"
    assert _state(hass, "sensor.device_50_status_light") == "poor_backhaul_signal"


async def test_extenders_appear_and_drop_out(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    assert hass.states.get("binary_sensor.device_50_connected") is None

    _extenders(router).append(extender_info(50))
    await tick(hass, seconds=61)
    assert _state(hass, "binary_sensor.device_50_connected") == STATE_ON
    ext = _device(hass, "sensor.device_50_backhaul")
    assert ext.via_device_id == _device(hass, "binary_sensor.fios_router_wan").id

    _extenders(router).clear()
    await tick(hass, seconds=61)
    assert _state(hass, "binary_sensor.device_50_connected") == STATE_OFF
    assert _state(hass, "sensor.device_50_backhaul") == STATE_UNAVAILABLE
