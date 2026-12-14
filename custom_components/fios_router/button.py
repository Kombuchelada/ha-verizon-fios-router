"""Reboot the router; run a speed test to an extender."""

from __future__ import annotations

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import FiosConnectionError, FiosError
from .coordinator import FiosConfigEntry, FiosCoordinator
from .entity import FiosEntity, FiosExtenderEntity, async_add_per_mac

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: FiosConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    speed_tests = entry.runtime_data.speed_tests
    async_add_entities([RebootButton(entry.runtime_data)])
    async_add_per_mac(
        entry,
        async_add_entities,
        lambda s: s.extenders if speed_tests.supported else (),
        lambda c, mac: (SpeedTestButton(c, mac),),
    )


class RebootButton(FiosEntity, ButtonEntity):
    _attr_name = "Reboot"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: FiosCoordinator) -> None:
        super().__init__(coordinator, "reboot")

    async def async_press(self) -> None:
        try:
            await self.coordinator.client.reboot()
        except FiosConnectionError:
            pass  # the router may drop the connection as it goes down
        except FiosError as err:
            raise HomeAssistantError(f"Router refused to reboot: {err}") from err


class SpeedTestButton(FiosExtenderEntity, ButtonEntity):
    """Tests the link between the router and this extender, not the internet.

    The test loads the extender's backhaul while it runs, so it only ever runs
    when pressed. Results arrive on the extender's speed test sensors.
    """

    _attr_name = "Speed test"
    _attr_icon = "mdi:speedometer"

    def __init__(self, coordinator: FiosCoordinator, mac: str) -> None:
        super().__init__(coordinator, mac, "speed_test")

    async def async_press(self) -> None:
        await self.coordinator.speed_tests.async_start(self._mac)
