"""Extender speed tests: started by a button, one at a time, followed until they finish.

The router runs the test; this only starts it and asks for the result every few
seconds, as the admin page does. Results are kept per extender until the next
test, not across restarts. A router that says it can't run them gets no speed
test entities.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING

from homeassistant.core import HassJob, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

from .api import FiosApiError, FiosAuthError, FiosError
from .models import SpeedTestResult, parse_speed_test_result

if TYPE_CHECKING:
    from .coordinator import FiosCoordinator

_LOGGER = logging.getLogger(__name__)

POLL = timedelta(seconds=5)
# The admin page gives up after 60 s; allow for slower links.
TIMEOUT = timedelta(seconds=180)
SPEED_TEST_FAILED = 500
SPEED_TEST_EXTENDERS = 1  # getSpeedTestMode: 1 extenders only, 2 extenders and WAN
# The keys that end the speed test entities' unique ids.
ENTITY_KEYS = ("speed_test", "speed_test_download", "speed_test_upload", "speed_test_latency")


class SpeedTests:
    def __init__(self, hass: HomeAssistant, coordinator: FiosCoordinator) -> None:
        self._hass = hass
        self._coordinator = coordinator
        self.results: dict[str, SpeedTestResult] = {}
        self.running: str | None = None  # the extender MAC under test
        self.supported = False
        self._support_read = False
        self._ip: str | None = None
        self._deadline: datetime | None = None
        self._cancel: Callable[[], None] | None = None
        self._job = HassJob(self._check, "fios_router speed test", cancel_on_shutdown=True)

    async def async_read_support(self, extenders: Iterable[str]) -> None:
        """Ask the router once, when it first lists extenders, whether it can run
        speed tests to them: some firmware with extenders says it can't."""
        if self._support_read or not extenders:
            return
        try:
            mode = await self._coordinator.client.speed_test_mode()
        except FiosAuthError:
            raise
        except FiosApiError as err:  # firmware without the endpoint
            _LOGGER.debug("No extender speed test mode: %s", err)
            mode = 0
        except FiosError as err:
            _LOGGER.debug("Extender speed test mode unread, asking next poll: %s", err)
            return
        self._support_read = True
        self.supported = mode >= SPEED_TEST_EXTENDERS
        if not self.supported:
            self._remove_entities()

    def _remove_entities(self) -> None:
        """Drop speed test entities an earlier version made for this router."""
        registry = er.async_get(self._hass)
        suffixes = tuple(f"_{key}" for key in ENTITY_KEYS)
        entry_id = self._coordinator.config_entry.entry_id
        for ent in er.async_entries_for_config_entry(registry, entry_id):
            if "_extender_" in ent.unique_id and ent.unique_id.endswith(suffixes):
                registry.async_remove(ent.entity_id)

    async def async_start(self, mac: str) -> None:
        if self.running:
            raise HomeAssistantError("An extender speed test is already running.")
        ext = self._coordinator.data.snapshot.extenders.get(mac)
        if ext is None or not ext.connected or not ext.ip:
            raise HomeAssistantError("The extender isn't connected to the router.")
        client = self._coordinator.client
        try:
            if await client.speed_test_mode() < SPEED_TEST_EXTENDERS:
                raise HomeAssistantError("The router reports it can't run extender speed tests.")
            await client.start_node_speed_test(ext.ip)
        except FiosError as err:
            raise HomeAssistantError(f"The router didn't start the speed test: {err}") from err
        self.running, self._ip = mac, ext.ip
        self._deadline = dt_util.utcnow() + TIMEOUT
        self._schedule()

    def async_stop(self) -> None:
        if self._cancel:
            self._cancel()
        self._cancel = None
        self.running = None

    def _schedule(self) -> None:
        self._cancel = async_call_later(self._hass, POLL, self._job)

    async def _check(self, _now: datetime) -> None:
        self._cancel = None
        if self.running is None:
            return
        try:
            raw = await self._coordinator.client.node_speed_test_result()
        except FiosApiError as err:
            if err.status == SPEED_TEST_FAILED:
                _LOGGER.warning("Extender speed test failed: %s", err)
                self._finish()
                return
            raw = None  # anything else may pass; keep asking until the deadline
        except FiosError:
            raw = None
        # One started from the admin page meanwhile is someone else's.
        ours = raw is not None and raw.get("ipAddress") in (None, self._ip)
        result = parse_speed_test_result(raw) if ours else None
        if result is not None:
            self.results[self.running] = result
            self._finish()
        elif dt_util.utcnow() >= self._deadline:
            _LOGGER.warning("Extender speed test gave no result within %s", TIMEOUT)
            self._finish()
        else:
            self._schedule()

    def _finish(self) -> None:
        self.running = None
        self._coordinator.async_update_listeners()
