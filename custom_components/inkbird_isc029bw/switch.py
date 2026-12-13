"""Switches: controller regulation (fan) and alerts on/off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import InkbirdConfigEntry, InkbirdRuntime
from .entity import InkbirdEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InkbirdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    rt = entry.runtime_data
    async_add_entities([RegulationSwitch(rt), AlertsSwitch(rt)])


class RegulationSwitch(InkbirdEntity, SwitchEntity):
    """Start/stop the controller's own pit regulation.

    The Inkbird decides when and how hard the fan blows to reach the pit
    target; Home Assistant only switches that regulation on or off.
    """

    _attr_translation_key = "regulation"
    _attr_icon = "mdi:fan"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "regulation")

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.fan_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_settings(fan_on=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_settings(fan_on=False)


class AlertsSwitch(InkbirdEntity, SwitchEntity, RestoreEntity):
    """Master switch for cook alerts and the Live Activity."""

    _attr_translation_key = "alerts"
    _attr_icon = "mdi:bell-ring"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "alerts")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self.runtime.alerts_enabled = last.state != "off"

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.runtime.alerts_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._set(False)

    def _set(self, value: bool) -> None:
        self.runtime.alerts_enabled = value
        if self.runtime.alerts:
            self.runtime.alerts.alerts_toggled(value)
        self.async_write_ha_state()
