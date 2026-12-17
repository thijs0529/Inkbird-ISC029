"""Preset selector: sets the pit target and all probe targets in one go."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import InkbirdConfigEntry, InkbirdRuntime
from .const import FAN_MODES, MEAT_PROBES, PRESET_NONE
from .entity import InkbirdEntity

PARALLEL_UPDATES = 1  # one write to the controller at a time


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InkbirdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    rt = entry.runtime_data
    entities: list[SelectEntity] = [PresetSelect(rt)]
    if rt.coordinator.has_fan_mode:
        entities.append(FanModeSelect(rt))
    async_add_entities(entities)


class PresetSelect(InkbirdEntity, SelectEntity, RestoreEntity):
    _attr_translation_key = "preset"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "preset")
        self._attr_current_option = PRESET_NONE

    @property
    def options(self) -> list[str]:
        # read live: presets can be edited from the dashboard (todo list)
        return [PRESET_NONE] + [p.name for p in self.runtime.presets]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state in self.options:
            self._attr_current_option = last.state
        self.runtime.preset = (
            None if self._attr_current_option == PRESET_NONE else self._attr_current_option
        )

    @property
    def available(self) -> bool:
        return True

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "presets": [
                {"name": p.name, "pit": p.pit, "core": p.core} for p in self.runtime.presets
            ]
        }

    async def async_select_option(self, option: str) -> None:
        self._attr_current_option = option
        self.runtime.preset = None if option == PRESET_NONE else option
        self.async_write_ha_state()
        preset = next((p for p in self.runtime.presets if p.name == option), None)
        if preset is None:
            return
        meat = min(self.coordinator.model.meat_probes, MEAT_PROBES)
        for i in range(meat):
            self.runtime.probe_targets[i] = preset.core
        # probe target number entities read from runtime; refresh them
        self.coordinator.async_update_listeners()
        await self.coordinator.async_set_pit_target(preset.pit)
        # models with probe alarms in the controller also get the core target there,
        # so the controller beeps by itself
        if self.coordinator.model.device_alarms:
            for i in range(meat):
                await self.coordinator.async_write_device_alarm(i, preset.core)


class FanModeSelect(InkbirdEntity, SelectEntity):
    """Automatic regulation, a fixed fan speed (no regulation) or off.

    Only on models with a fixed fan speed setting (ISC-007BW over Wi-Fi, untested).
    """

    _attr_translation_key = "fan_mode"
    _attr_options = FAN_MODES

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "fan_mode")

    @property
    def current_option(self) -> str | None:
        return self.coordinator.fan_mode

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_fan_mode(option)
