"""scripts/scrub.py: raw router responses in, shareable fixtures out."""

from __future__ import annotations

import ipaddress
import json
import pathlib
import re
import subprocess
import sys
from typing import Any

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "scrub.py"

MAC = "A4:83:E7:12:34:56"
OTHER_MAC = "3C:22:FB:9A:BC:DE"
PUBLIC_V4 = "98.114.22.7"
GLOBAL_V6 = "2600:4040:a1b2:c3d4::1"
EUI64 = "fe80::a683:e7ff:fe12:3456"  # MAC's EUI-64 interface ID
HOSTNAME = "smith-macbook"
SERIAL = "XYZ7Q1234567"
WIFI_KEY = "hunter2-correct-horse"
SSID = "SmithHouse-Guest"

# The shape of a CHR30A's answers, cut down to the fields that carry personal data.
RAW = {
    "CRSP_getRouterDetails.json": {
        "ipv4AddressWan": PUBLIC_V4,
        "ipv6AddressWan": GLOBAL_V6,
        "linkLocalAddress": EUI64,
        "serialNumber": SERIAL,
        "upstreamInterfaceMACaddress": MAC,
    },
    "CRSP_getDeviceDetails.json": {
        "deviceList": [
            {"mac": MAC, "hostName": HOSTNAME, "deviceName": HOSTNAME, "ipv6LLAddress": EUI64},
            {"mac": OTHER_MAC},
        ],
    },
    "CRSP_getWifiDetailsByNetworkType.json": {
        "wifiInfoList": [{"radioAlias": "WLAN_5G", "ssid": SSID, "key": WIFI_KEY, "enabled": True}],
    },
}
# What must not survive. For addresses, the part that identifies the household:
# the IPv6 /64, and the MAC inside the EUI-64. For the SSID, the name before -Guest.
ORIGINALS = [
    MAC,
    OTHER_MAC,
    PUBLIC_V4,
    "2600:4040:a1b2:c3d4",
    "a683:e7ff:fe12:3456",
    HOSTNAME,
    SERIAL,
    WIFI_KEY,
    "SmithHouse",
]


@pytest.fixture
def scrubbed(tmp_path: pathlib.Path) -> dict[str, Any]:
    raw, out = tmp_path / "raw", tmp_path / "fixtures"
    raw.mkdir()
    for name, body in RAW.items():
        (raw / name).write_text(json.dumps(body))
    subprocess.run([sys.executable, SCRIPT, raw, out], check=True)
    return {f.name: json.loads(f.read_text()) for f in out.glob("*.json")}


def _all_keys(node: Any) -> set[str]:
    if isinstance(node, dict):
        return set(node).union(*map(_all_keys, node.values()))
    if isinstance(node, list):
        return set().union(*map(_all_keys, node))
    return set()


def test_no_personal_data_survives(scrubbed: dict[str, Any]) -> None:
    assert scrubbed.keys() == RAW.keys()
    text = json.dumps(scrubbed).lower()
    assert [v for v in ORIGINALS if v.lower() in text] == []
    assert "key" not in _all_keys(scrubbed)


def test_same_value_same_fake_across_files(scrubbed: dict[str, Any]) -> None:
    router = scrubbed["CRSP_getRouterDetails.json"]
    device, other = scrubbed["CRSP_getDeviceDetails.json"]["deviceList"]
    assert re.fullmatch(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}", device["mac"], re.I)
    assert device["mac"] == router["upstreamInterfaceMACaddress"]
    assert other["mac"] != device["mac"]  # not one fake for every MAC
    assert device["ipv6LLAddress"] == router["linkLocalAddress"]
    assert device["hostName"] == device["deviceName"]


def test_public_addresses_land_in_documentation_ranges(scrubbed: dict[str, Any]) -> None:
    router = scrubbed["CRSP_getRouterDetails.json"]
    assert ipaddress.ip_address(router["ipv4AddressWan"]) in ipaddress.ip_network("203.0.113.0/24")
    assert ipaddress.ip_address(router["ipv6AddressWan"]) in ipaddress.ip_network("2001:db8::/32")
    assert ipaddress.ip_address(router["linkLocalAddress"]).is_link_local
