"""UPnP, guest Wi-Fi, per-device internet access, reboot, extender speed test — against
the fake only."""

from __future__ import annotations

from aiohttp import web
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import tick
from .fake_router import FakeRouter, extender_info

MAC = "02:00:00:00:00:06"


async def _call(hass: HomeAssistant, domain: str, service: str, entity_id: str) -> None:
    await hass.services.async_call(domain, service, {ATTR_ENTITY_ID: entity_id}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_polling_never_writes(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    for _ in range(3):
        await tick(hass, seconds=61)
    assert router.writes_seen() == []


async def test_upnp_switch_round_trip(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    entity_id = "switch.fios_router_upnp"
    assert hass.states.get(entity_id).state == STATE_OFF
    await _call(hass, "switch", "turn_on", entity_id)
    assert hass.states.get(entity_id).state == STATE_ON
    await _call(hass, "switch", "turn_off", entity_id)
    assert hass.states.get(entity_id).state == STATE_OFF
    assert router.writes_seen() == [
        ("/CRSP/updateUpnpConfig", {"enabled": True, "autoCleanEnabled": True}),
        ("/CRSP/updateUpnpConfig", {"enabled": False, "autoCleanEnabled": True}),
    ]


async def test_guest_wifi_with_son_writes_only_the_son_band(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    entity_id = "switch.fios_router_guest_wi_fi"
    assert hass.states.get(entity_id).state == STATE_OFF
    await _call(hass, "switch", "turn_on", entity_id)
    # Held at the requested state while the radios settle...
    assert hass.states.get(entity_id).state == STATE_ON
    assert router.writes_seen() == [
        (
            "/CRSP/updateWifiDetailsByNetworkType",
            {"networkType": 1, "wifiInfoList": [{"radioAlias": "WLAN_24G", "enabled": True}]},
        )
    ]
    # ...then read back from the router.
    await tick(hass, seconds=16)
    assert hass.states.get(entity_id).state == STATE_ON
    assert all(
        w["enabled"] for w in router.data["/CRSP/getWifiDetailsByNetworkType"]["wifiInfoList"]
    )


async def test_guest_wifi_without_son_writes_every_band(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    router.data["/CRSP/getWifiDetailsByNetworkType"]["sonEnabled"] = False
    await tick(hass, seconds=61)
    await _call(hass, "switch", "turn_on", "switch.fios_router_guest_wi_fi")
    ((_path, body),) = router.writes_seen()
    assert sorted(b["radioAlias"] for b in body["wifiInfoList"]) == [
        "WLAN_24G",
        "WLAN_5G",
        "WLAN_6G",
    ]
    assert all(b == {"radioAlias": b["radioAlias"], "enabled": True} for b in body["wifiInfoList"])


async def test_internet_access_switch_blocks_one_device(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "switch", "fios_router", f"TEST0000SERIAL_internet_{MAC.replace(':', '').lower()}"
    )
    assert registry.async_get(entity_id).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    registry.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(loaded.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == STATE_ON
    await _call(hass, "switch", "turn_off", entity_id)
    assert hass.states.get(entity_id).state == STATE_OFF
    await _call(hass, "switch", "turn_on", entity_id)
    assert hass.states.get(entity_id).state == STATE_ON
    assert router.writes_seen() == [
        (f"/CRSP/updateDeviceDetails/{MAC}", {"blocked": True}),
        (f"/CRSP/updateDeviceDetails/{MAC}", {"blocked": False}),
    ]


async def test_reboot_sends_only_a_reboot(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    await _call(hass, "button", "press", "button.fios_router_reboot")
    assert router.reboots == 1
    # action 1/2 on this endpoint are factory resets; the body must be exactly this.
    assert router.writes_seen() == [("/CRSP/updateRouterDetails", {"action": 0})]


async def test_refused_write_surfaces_as_an_error(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    def refuse(_body, _path):
        raise web.HTTPInternalServerError

    router.writes["/CRSP/updateUpnpConfig"] = refuse
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "switch", "turn_on", {ATTR_ENTITY_ID: "switch.fios_router_upnp"}, blocking=True
        )


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/CRSP/updateRouterDetails", {"action": 1}),  # factory reset
        ("/CRSP/updateRouterDetails", {"action": 2}),  # factory reset, keeping the admin password
        ("/CRSP/updateRouterDetails", {"action": False}),  # == 0 in Python, sent as false
        ("/CRSP/updateRouterDetails", {"action": 0.0}),  # == 0 in Python, sent as 0.0
        ("/CRSP/updateRouterDetails", {"action": 0, "reset": 1}),
        ("/CRSP/updateRouterDetails/", {"action": 1}),
        ("/CRSP/updateRouterDetails?x=1", {"action": 1}),
        ("//CRSP/updateRouterDetails", {"action": 1}),
        ("/CRSP/./updateRouterDetails", {"action": 1}),
        ("/CRSP/x/../updateRouterDetails", {"action": 1}),
        ("/CRSP/update%52outerDetails", {"action": 1}),
        ("/crsp/updaterouterdetails", {"action": 1}),
    ],
)
async def test_client_refuses_any_other_router_details_body(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter, path: str, body: object
) -> None:
    # updateRouterDetails is also the factory reset: however the path is spelled, the only
    # body that may reach it is the reboot's {"action": 0}, byte for byte.
    with pytest.raises(ValueError, match=r"^refusing "):
        await loaded.runtime_data.client.call(path, body)
    assert router.writes_seen() == []


async def test_guest_wifi_second_press_restarts_the_wait(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    entity_id = "switch.fios_router_guest_wi_fi"
    await _call(hass, "switch", "turn_on", entity_id)
    await tick(hass, seconds=10)
    await _call(hass, "switch", "turn_off", entity_id)
    await tick(hass, seconds=6)  # the first press's timer would have fired here
    assert hass.states.get(entity_id).state == STATE_OFF
    await tick(hass, seconds=10)
    assert hass.states.get(entity_id).state == STATE_OFF


async def _setup_with_extender(
    hass: HomeAssistant, entry: MockConfigEntry, router: FakeRouter, speed_test_mode: int
) -> None:
    router.data["/CRSP/getRouterDetails"]["extenderInfoList"] = [extender_info(50)]
    router.data["/CRSP/getSpeedTestMode"] = {"speedTestMode": speed_test_mode}
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_extender_speed_test_reports_only_a_finished_result(
    hass: HomeAssistant, entry: MockConfigEntry, router: FakeRouter
) -> None:
    await _setup_with_extender(hass, entry, router, speed_test_mode=1)
    await _call(hass, "button", "press", "button.device_50_speed_test")
    assert router.writes_seen() == [("/CRSP/startNodeSpeedTest", {"ipAddress": "192.168.1.150"})]

    router.speed_test.update(downloadMbps=941.2)  # upload and latency still running
    await tick(hass, seconds=6)
    assert router.count("/CRSP/getNodeSpeedTestResult") == 1
    assert hass.states.get("sensor.device_50_speed_test_download").state == STATE_UNKNOWN

    router.speed_test.update(uploadMbps=873.5, latencyMs=4)
    await tick(hass, seconds=6)
    assert hass.states.get("sensor.device_50_speed_test_download").state == "941.2"
    assert hass.states.get("sensor.device_50_speed_test_upload").state == "873.5"
    assert hass.states.get("sensor.device_50_speed_test_latency").state == "4"

    await tick(hass, seconds=30)
    assert router.count("/CRSP/getNodeSpeedTestResult") == 2  # done asking


async def test_failed_speed_test_stops_asking(
    hass: HomeAssistant, entry: MockConfigEntry, router: FakeRouter
) -> None:
    await _setup_with_extender(hass, entry, router, speed_test_mode=1)
    await _call(hass, "button", "press", "button.device_50_speed_test")
    router.speed_test_error = "Speed test failed"
    await tick(hass, seconds=6)
    await tick(hass, seconds=30)
    assert router.count("/CRSP/getNodeSpeedTestResult") == 1
    assert hass.states.get("sensor.device_50_speed_test_download").state == STATE_UNKNOWN
    # Not stuck as running: the next press starts a new test.
    router.speed_test_error = None
    await _call(hass, "button", "press", "button.device_50_speed_test")
    assert router.count("/CRSP/startNodeSpeedTest") == 2


async def test_no_speed_test_entities_where_the_router_cannot_run_one(
    hass: HomeAssistant, entry: MockConfigEntry, router: FakeRouter
) -> None:
    # 0.2.0 made them on every router with extenders; some firmware answers mode 0.
    await _setup_with_extender(hass, entry, router, speed_test_mode=1)
    registry = er.async_get(hass)
    assert registry.async_get("button.device_50_speed_test")
    router.data["/CRSP/getSpeedTestMode"] = {"speedTestMode": 0}
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    for entity_id in (
        "button.device_50_speed_test",
        "sensor.device_50_speed_test_download",
        "sensor.device_50_speed_test_upload",
        "sensor.device_50_speed_test_latency",
    ):
        assert registry.async_get(entity_id) is None, entity_id
        assert hass.states.get(entity_id) is None, entity_id
    assert hass.states.get("sensor.device_50_backhaul").state == "6 GHz"
    assert router.writes_seen() == []


async def test_speed_test_appears_with_an_extender_paired_later(
    hass: HomeAssistant, loaded: MockConfigEntry, router: FakeRouter
) -> None:
    assert router.count("/CRSP/getSpeedTestMode") == 0  # no extenders, nothing to ask
    router.data["/CRSP/getRouterDetails"]["extenderInfoList"] = [extender_info(50)]
    router.data["/CRSP/getSpeedTestMode"] = {"speedTestMode": 1}
    await tick(hass, seconds=61)
    assert hass.states.get("button.device_50_speed_test")
    assert hass.states.get("sensor.device_50_speed_test_download").state == STATE_UNKNOWN

    await tick(hass, seconds=61)
    await tick(hass, seconds=61)
    assert router.count("/CRSP/getSpeedTestMode") == 1  # asked once, not every poll
