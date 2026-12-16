"""Preset selector: sets the pit target and all probe targets in one go."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import InkbirdConfigEntry, InkbirdRuntime
from .const import MEAT_PROBES, PRESET_NONE
from .entity import InkbirdEntity
from .protocol import c_to_f10


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InkbirdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([PresetSelect(entry.runtime_data)])


class PresetSelect(InkbirdEntity, SelectEntity, RestoreEntity):
    _attr_translation_key = "preset"
    _attr_icon = "mdi:chef-hat"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "preset")
        self._attr_options = [PRESET_NONE] + [p.name for p in rt.presets]
        self._attr_current_option = PRESET_NONE

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.state in self._attr_options:
            self._attr_current_option = last.state
        self.runtime.preset = None if self._attr_current_option == PRESET_NONE else self._attr_current_option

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
        await self.coordinator.async_write_settings(grill_target_f10=c_to_f10(preset.pit))
        # models with probe alarms in the controller also get the core target there,
        # so the controller beeps by itself
        if self.coordinator.model.device_alarms:
            for i in range(meat):
                await self.coordinator.async_write_device_alarm(i, preset.core)
