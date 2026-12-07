#!/usr/bin/env python3
"""screenshots.py — screenshot the integration in a throwaway Home Assistant.

Starts the fake CHR30A from tests/fake_router.py on 127.0.0.1, boots Home
Assistant on 127.0.0.1 with a temporary config dir, onboards a throwaway user,
adds the integration through the normal config flow against the fake router,
polls it a few times so WAN download/upload have rates, and captures the
device page and the WAN download history in light and dark:

    device-light.png  device-dark.png  history-light.png  history-dark.png

Everything it starts (Home Assistant, the fake router, the browser) is stopped
on exit, including on failure or Ctrl-C, and the config dir is deleted. It
never contacts a real router: the only host it configures is the fake one, and
the browser can reach 127.0.0.1 only. Nothing it sets up loads a discovery
integration (ssdp, zeroconf, dhcp, ...): the configuration names its
integrations one by one, with no default_config, and neither it nor the
integration's manifest names a FORBIDDEN one, which is checked before Home
Assistant starts. Once Home Assistant is up, a tripwire refuses to go on if one
loaded anyway. A run takes about two minutes.

Setup (once, in the dev venv from README > Development):

    .venv/bin/pip install -r requirements_screenshots.txt

Run from the repo root:

    .venv/bin/python scripts/screenshots.py [--out docs/images] [--port 0]
        [--viewport 1280x1000] [--scale 1] [--chromium PATH]

Chromium: Playwright's own build if installed (`.venv/bin/playwright install
chromium`), else the system's chromium / google-chrome, or --chromium PATH.

Between runs only live values differ: the clock times on the history graph's
axis and in its date-range picker.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
from datetime import UTC, datetime
import json
import os
import pathlib
import secrets
import shutil
import signal
import socket
import sys
import tempfile
import time
from urllib.parse import urlencode

import aiohttp
from homeassistant.components.http import config as http_config

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))  # fake_router alone: the tests package pulls in pytest

from fake_router import PASSWORD, USER, FakeRouter, self_signed_context  # noqa: E402  (after the sys.path line)

DOMAIN = "fios_router"
HISTORY_KEY = "wan_download_rate"  # unique_id suffix of the entity whose history is shot
# WAN download/upload in Mbit/s over successive polls, one router-minute apart:
# the history graph's line, and (last pair) the values on the device page.
WAN_PROFILE = [(380, 31), (455, 42), (290, 25), (120, 12), (95, 9), (310, 28), (520, 47), (412, 38)]
# Integrations that look at the LAN (and so could reach a real router) or the
# internet. None of them may be loaded: preflight() checks nothing asks for them,
# and run() checks none loaded.
FORBIDDEN = {"bluetooth", "cloud", "dhcp", "ssdp", "upnp", "usb", "zeroconf"}
STARTUP_TIMEOUT = 180

CONFIGURATION = """\
homeassistant:
  name: Home
  time_zone: America/New_York
  country: US
  currency: USD
  unit_system: us_customary
  latitude: 0
  longitude: 0
  elevation: 0
frontend:
config:
history:
recorder:
"""

# Onboarding steps other than the user: marked done up front, because the
# core_config step sets up integrations that reach the internet (met, radio_browser).
ONBOARDING = {
    "version": 4,
    "minor_version": 1,
    "key": "onboarding",
    "data": {"done": ["core_config", "analytics", "integration"]},
}


def http_storage(port: int) -> dict:
    """The HTTP server config as already confirmed in the UI: 127.0.0.1 only.

    Home Assistant 2026.10 keeps it in storage; an `http:` YAML block would be
    migrated as an unconfirmed trial, with a confirm dialog over every page.
    """
    stable = http_config.HTTP_STORAGE_SCHEMA({"server_host": ["127.0.0.1"], "server_port": port})
    return {
        "version": http_config.STORAGE_VERSION,
        "minor_version": http_config.STORAGE_MINOR_VERSION,
        "key": http_config.STORAGE_KEY,
        "data": {
            "stable": {
                **stable,
                "created_at": "2026-01-01T00:00:00+00:00",
                "error": None,
                "error_message": None,
            },
            "pending": None,
            "yaml_migration_done": True,
        },
    }


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--out",
        type=pathlib.Path,
        default=ROOT / "docs" / "images",
        help="output directory for the PNGs (default: docs/images)",
    )
    p.add_argument(
        "--port",
        type=int,
        default=0,
        help="Home Assistant port on 127.0.0.1 (default: 0, a free one)",
    )
    p.add_argument(
        "--viewport",
        default="1280x1000",
        help="browser viewport, WIDTHxHEIGHT in CSS pixels (default: %(default)s)",
    )
    p.add_argument(
        "--scale",
        type=float,
        default=1,
        help="device scale factor; image size = viewport x scale (default: %(default)s)",
    )
    p.add_argument(
        "--chromium", help="Chromium/Chrome executable (default: Playwright's, else the system's)"
    )
    args = p.parse_args()
    try:
        w, h = (int(x) for x in args.viewport.lower().split("x"))
    except ValueError:
        p.error("--viewport must look like 1280x1000")
    args.viewport = {"width": w, "height": h}
    return args


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def log(msg: str) -> None:
    print(f"screenshots: {msg}", file=sys.stderr, flush=True)


class HomeAssistant:
    """A Home Assistant process on 127.0.0.1 with a throwaway config dir."""

    def __init__(self, config: pathlib.Path, port: int) -> None:
        self.config, self.port = config, port
        self.url = f"http://127.0.0.1:{port}"
        self.proc: asyncio.subprocess.Process | None = None
        self.token = ""

    async def start(self, session: aiohttp.ClientSession) -> None:
        (self.config / "configuration.yaml").write_text(CONFIGURATION)
        (self.config / ".storage").mkdir()
        (self.config / ".storage" / "onboarding").write_text(json.dumps(ONBOARDING))
        (self.config / ".storage" / "http").write_text(json.dumps(http_storage(self.port)))
        (self.config / "custom_components").mkdir()
        (self.config / "custom_components" / DOMAIN).symlink_to(ROOT / "custom_components" / DOMAIN)
        self.proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "homeassistant",
            "--config",
            str(self.config),
            "--skip-pip",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,  # its own process group, so stop() reaches any children
        )
        log(f"Home Assistant pid {self.proc.pid} on {self.url}, config {self.config}")
        deadline = time.monotonic() + STARTUP_TIMEOUT
        while time.monotonic() < deadline:
            if self.proc.returncode is not None:
                raise RuntimeError(
                    f"Home Assistant exited with {self.proc.returncode}\n{self.log_tail()}"
                )
            with contextlib.suppress(aiohttp.ClientError):
                async with session.get(f"{self.url}/api/onboarding") as r:
                    if r.status == 200:
                        return
            await asyncio.sleep(1)
        raise RuntimeError(f"Home Assistant not up after {STARTUP_TIMEOUT}s\n{self.log_tail()}")

    def log_tail(self, lines: int = 40) -> str:
        path = self.config / "home-assistant.log"
        return (
            "\n".join(path.read_text(errors="replace").splitlines()[-lines:])
            if path.exists()
            else "(no log)"
        )

    async def stop(self) -> None:
        if not self.proc or self.proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self.proc.pid, signal.SIGTERM)
        try:
            await asyncio.wait_for(self.proc.wait(), 60)
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.proc.pid, signal.SIGKILL)
            await self.proc.wait()
        log("Home Assistant stopped")

    # --- API ------------------------------------------------------------------

    async def onboard(self, session: aiohttp.ClientSession) -> dict:
        """Create the owner through onboarding and trade the auth code for tokens."""
        client_id = f"{self.url}/"
        async with session.post(
            f"{self.url}/api/onboarding/users",
            json={
                "client_id": client_id,
                "name": "Demo",
                "username": "demo",
                "password": secrets.token_urlsafe(16),
                "language": "en",
            },
        ) as r:
            r.raise_for_status()
            code = (await r.json())["auth_code"]
        async with session.post(
            f"{self.url}/auth/token",
            data={"grant_type": "authorization_code", "code": code, "client_id": client_id},
        ) as r:
            r.raise_for_status()
            tokens = await r.json()
        self.token = tokens["access_token"]
        return {**tokens, "hassUrl": self.url, "clientId": client_id}

    def _auth(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"}

    async def components(self, session: aiohttp.ClientSession) -> set[str]:
        async with session.get(f"{self.url}/api/config", headers=self._auth()) as r:
            r.raise_for_status()
            return set((await r.json())["components"])

    async def add_integration(self, session: aiohttp.ClientSession, host: str) -> str:
        """Run the integration's config flow as the UI does. Returns the entry id."""
        flow_url = f"{self.url}/api/config/config_entries/flow"
        async with session.post(flow_url, headers=self._auth(), json={"handler": DOMAIN}) as r:
            r.raise_for_status()
            flow = await r.json()
        if flow["type"] != "form" or flow["step_id"] != "user":
            raise RuntimeError(f"config flow did not start at the user step: {flow}")
        async with session.post(
            f"{flow_url}/{flow['flow_id']}",
            headers=self._auth(),
            json={"host": host, "username": USER, "password": PASSWORD},
        ) as r:
            r.raise_for_status()
            result = await r.json()
        if result["type"] != "create_entry":
            raise RuntimeError(f"config flow did not create an entry: {result}")
        return result["result"]["entry_id"]

    async def ws(self, session: aiohttp.ClientSession, *commands: dict) -> list:
        """Send websocket commands, one after another; return their results."""
        results = []
        async with session.ws_connect(f"{self.url}/api/websocket") as ws:
            await ws.receive_json()  # auth_required
            await ws.send_json({"type": "auth", "access_token": self.token})
            if (await ws.receive_json())["type"] != "auth_ok":
                raise RuntimeError("websocket auth failed")
            for i, cmd in enumerate(commands, 1):
                await ws.send_json({"id": i, **cmd})
                msg = await ws.receive_json()
                if not msg.get("success"):
                    raise RuntimeError(f"{cmd['type']}: {msg}")
                results.append(msg["result"])
        return results

    async def states(self, session: aiohttp.ClientSession) -> dict[str, str]:
        async with session.get(f"{self.url}/api/states", headers=self._auth()) as r:
            r.raise_for_status()
            return {s["entity_id"]: s["state"] for s in await r.json()}

    async def wait_loaded(
        self, session: aiohttp.ClientSession, entry_id: str
    ) -> tuple[str, dict[str, str]]:
        """Wait until every entity of the entry has a state.

        Returns the device id and the entity ids keyed by unique_id (serial_key).
        """
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            devices, entities = await self.ws(
                session,
                {"type": "config/device_registry/list"},
                {"type": "config/entity_registry/list"},
            )
            device = next((d for d in devices if entry_id in d["config_entries"]), None)
            mine = {
                e["unique_id"]: e["entity_id"]
                for e in entities
                if e["config_entry_id"] == entry_id and not e["disabled_by"]
            }
            states = await self.states(session)
            if (
                device
                and mine
                and all(states.get(e, "unavailable") != "unavailable" for e in mine.values())
            ):
                log(f"{len(mine)} entities loaded on device {device['id']}")
                return device["id"], mine
            await asyncio.sleep(1)
        raise RuntimeError(f"integration did not load\n{self.log_tail()}")

    async def poll(self, session: aiohttp.ClientSession, entity_id: str, expect: str) -> None:
        """Ask the integration to poll now, as the update_entity action does, and
        wait until the entity shows `expect`."""
        async with session.post(
            f"{self.url}/api/services/homeassistant/update_entity",
            headers=self._auth(),
            json={"entity_id": entity_id},
        ) as r:
            r.raise_for_status()
        deadline = time.monotonic() + 30
        while (state := (await self.states(session)).get(entity_id)) != expect:
            if time.monotonic() > deadline:
                raise RuntimeError(f"{entity_id} is {state!r} after a poll, expected {expect!r}")
            await asyncio.sleep(0.2)

    async def ignore_core_issues(self, session: aiohttp.ClientSession) -> None:
        """Ignore Home Assistant's own repairs (such as "Core installs are
        deprecated"), as a user would, so no badge shows on Settings. Repairs
        raised by this integration stay visible."""
        [result] = await self.ws(session, {"type": "repairs/list_issues"})
        core = [i for i in result["issues"] if i["domain"] == "homeassistant" and not i["ignored"]]
        if core:
            await self.ws(
                session,
                *(
                    {
                        "type": "repairs/ignore_issue",
                        "domain": i["domain"],
                        "issue_id": i["issue_id"],
                        "ignore": True,
                    }
                    for i in core
                ),
            )


def preflight() -> None:
    """Refuse to start if the configuration or the integration's manifest asks for a
    discovery integration (or default_config, which loads them all)."""
    asked = {line.split(":")[0] for line in CONFIGURATION.splitlines() if line[:1].isalpha()}
    manifest = json.loads((ROOT / "custom_components" / DOMAIN / "manifest.json").read_text())
    asked |= set(manifest.get("dependencies", [])) | set(manifest.get("after_dependencies", []))
    if bad := asked & (FORBIDDEN | {"default_config"}):
        raise RuntimeError(f"refusing to start: {sorted(bad)} would load a discovery integration")


def entity(entities: dict[str, str], key: str) -> str:
    return next(e for uid, e in entities.items() if uid.endswith(f"_{key}"))


def advance_wan_counters(fake: FakeRouter, down_mbps: int, up_mbps: int) -> None:
    """Move the fake's WAN byte counters and their timestamp on by one minute at
    the given rates, so the next poll derives those WAN download/upload rates."""
    connections = fake.data["/CRSP/getNetworkConnections"]
    connections["timestamp"] += 60_000
    for c in connections["networkConnectionsList"]:
        if c["alias"] == "broadband":
            c["rxBytes"] += down_mbps * 60 * 1_000_000 // 8
            c["txBytes"] += up_mbps * 60 * 1_000_000 // 8


async def shoot(
    args: argparse.Namespace, base: str, tokens: dict, pages: dict[str, tuple[str, str]]
) -> list[pathlib.Path]:
    """Screenshot each page (name -> (path, element to wait for)) in light and dark."""
    from playwright.async_api import async_playwright

    args.out.mkdir(parents=True, exist_ok=True)
    written = []
    async with async_playwright() as pw:
        exe = args.chromium
        if not exe and not await asyncio.to_thread(
            pathlib.Path(pw.chromium.executable_path).exists
        ):
            exe = shutil.which("chromium") or shutil.which("google-chrome")
        browser = await pw.chromium.launch(executable_path=exe)
        try:
            for scheme in ("light", "dark"):
                context = await browser.new_context(
                    viewport=args.viewport,
                    device_scale_factor=args.scale,
                    color_scheme=scheme,
                    locale="en-US",
                    timezone_id="America/New_York",
                )
                # 127.0.0.1 only: no CDN, no LAN, nothing that varies between runs.
                await context.route(
                    lambda url: not url.startswith(base), lambda route: route.abort()
                )
                tokens = {
                    **tokens,
                    "expires": int(time.time() * 1000) + tokens["expires_in"] * 1000,
                }
                await context.add_init_script(
                    f"localStorage.setItem('hassTokens', {json.dumps(json.dumps(tokens))});"
                )
                page = await context.new_page()
                for name, (url, element) in pages.items():
                    await page.goto(base + url, wait_until="networkidle")
                    await page.wait_for_selector(element, state="attached", timeout=30_000)
                    await page.wait_for_load_state("networkidle")
                    await page.wait_for_timeout(2000)  # charts and lazy cards settle
                    path = args.out / f"{name}-{scheme}.png"
                    await page.screenshot(path=path, animations="disabled", caret="hide")
                    written.append(path)
                    log(f"wrote {path}")
                await context.close()
        finally:
            await browser.close()
    return written


async def run(args: argparse.Namespace) -> None:
    preflight()
    port = args.port or free_port()
    workdir = pathlib.Path(tempfile.mkdtemp(prefix="fios-screenshots-"))
    fake = FakeRouter()
    hass = HomeAssistant(workdir / "config", port)
    (workdir / "config").mkdir()
    (workdir / "tls").mkdir()
    try:
        await fake.start(self_signed_context(workdir / "tls"))
        log(f"fake router on https://{fake.base_url}")
        async with aiohttp.ClientSession() as session:
            await hass.start(session)
            tokens = await hass.onboard(session)
            loaded = await hass.components(session)
            if loaded & FORBIDDEN:
                raise RuntimeError(
                    f"refusing to continue: {sorted(loaded & FORBIDDEN)} loaded anyway"
                )
            entry_id = await hass.add_integration(session, fake.base_url)
            device_id, entities = await hass.wait_loaded(session, entry_id)
            rate = entity(entities, HISTORY_KEY)
            start = datetime.now(UTC)
            for down, up in WAN_PROFILE:
                advance_wan_counters(fake, down, up)
                await hass.poll(session, rate, f"{down:.1f}")
            # Polls on request are debounced (10 s apart); give the last value a step's width too.
            await asyncio.sleep((datetime.now(UTC) - start).total_seconds() / len(WAN_PROFILE))
            window = {
                "entity_id": rate,
                "start_date": start.isoformat(),
                "end_date": datetime.now(UTC).isoformat(),
            }
            await hass.ignore_core_issues(session)
            await shoot(
                args,
                hass.url,
                tokens,
                {
                    "device": (f"/config/devices/device/{device_id}", "ha-config-device-page"),
                    "history": (f"/history?{urlencode(window)}", "ha-panel-history"),
                },
            )
    finally:
        await hass.stop()
        await fake.stop()
        shutil.rmtree(workdir, ignore_errors=True)
        log("fake router stopped, config dir removed")


def main() -> int:
    args = parse_args()
    loop = asyncio.new_event_loop()
    task = loop.create_task(run(args))
    # SIGTERM and SIGHUP cancel the run like Ctrl-C does, so the finally block stops everything.
    for sig in (signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(sig, task.cancel)
    try:
        loop.run_until_complete(task)
    except KeyboardInterrupt:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            loop.run_until_complete(task)
        return 130
    except asyncio.CancelledError:
        return 143
    except Exception as err:
        log(f"failed: {err}")
        return 1
    finally:
        loop.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
