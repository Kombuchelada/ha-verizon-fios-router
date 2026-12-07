"""scripts/live_check.py only reads, and its summary names nothing on the network."""

from __future__ import annotations

import importlib.util
import ipaddress
import json
import pathlib
import re
from typing import Any

import pytest

from .fake_router import FIXTURES, PASSWORD, USER, FakeRouter

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "live_check.py"
MAC = re.compile(r"^[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}$")
NAME_KEYS = {"hostName", "deviceName", "connectedVia", "ssid", "connectedSSID", "serialNumber"}


def identifiers(node: Any, key: str = "") -> set[str]:
    """Every address, MAC, name and serial in a fixture."""
    if isinstance(node, dict):
        return set().union(*(identifiers(v, k) for k, v in node.items()))
    if isinstance(node, list):
        return set().union(*(identifiers(v, key) for v in node))
    if not isinstance(node, str) or not node:
        return set()
    if key in NAME_KEYS or MAC.match(node):
        return {node}
    try:
        ipaddress.ip_interface(node)
    except ValueError:
        return set()
    return {node}


def load_live_check():
    spec = importlib.util.spec_from_file_location("live_check", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_live_check_reads_only_and_prints_no_identifiers(
    router: FakeRouter, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FIOS_HOST", router.base_url)
    monkeypatch.setenv("FIOS_USERNAME", USER)
    monkeypatch.setenv("FIOS_PASSWORD", PASSWORD)

    assert await load_live_check().main(None) == 0

    assert router.writes_seen() == []
    assert router.count("/CRSP/open/login") == 1
    assert router.sessions == {}  # logged out
    summary = capsys.readouterr().out
    known = set().union(*(identifiers(json.loads(f.read_text())) for f in FIXTURES.glob("*.json")))
    assert len(known) > 50  # the fixtures' MACs, addresses and names, not an empty set
    assert sorted(v for v in known if v in summary) == []
