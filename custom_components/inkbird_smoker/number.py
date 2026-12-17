"""Numbers: pit target (written to the controller) and per-probe core targets."""

from __future__ import annotations

import logging

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import InkbirdConfigEntry, InkbirdRuntime
from .const import DEFAULT_PIT_DEVIATION, MEAT_PROBES, OPT_PIT_DEVIATION
from .entity import InkbirdEntity

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 1  # one write to the controller at a time


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InkbirdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    rt = entry.runtime_data
    model = rt.coordinator.model
    meat = min(model.meat_probes, MEAT_PROBES)
    entities: list[NumberEntity] = [PitTargetNumber(rt)]
    entities += [ProbeTargetNumber(rt, i) for i in range(meat)]
    entities.append(PitMarginNumber(rt))
    if model.device_alarms:
        entities += [DeviceAlarmNumber(rt, i) for i in range(meat)]
    if rt.coordinator.has_fan_mode:
        entities.append(FixedFanSpeedNumber(rt))
    async_add_entities(entities)


class PitTargetNumber(InkbirdEntity, NumberEntity):
    """Pit target on the controller (°C, like its display)."""

    _attr_translation_key = "pit_target_set"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 40
    _attr_native_max_value = 300
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "pit_target_set")

    @property
    def available(self) -> bool:
        # grey instead of a switch that only throws an error
        return super().available and self.coordinator.can_write_settings

    @property
    def native_value(self) -> float | None:
        if self.coordinator.guard_active and self.coordinator.guard.target is not None:
            return round(
                self.coordinator.guard.target
            )  # what you asked for, not the stepped target
        c = self.coordinator.data.grill_target_c
        return None if c is None else round(c)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_pit_target(value)


class ProbeTargetNumber(InkbirdEntity, RestoreNumber):
    """Core temperature target for a meat probe (kept in Home Assistant)."""

    _attr_translation_key = "probe_target"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 30
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, rt: InkbirdRuntime, index: int) -> None:
        super().__init__(rt, f"probe_{index + 1}_target")
        self._index = index
        self._attr_translation_placeholders = {"number": str(index + 1)}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) is not None:
            self.runtime.probe_targets[self._index] = last.native_value

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> float | None:
        return self.runtime.probe_targets[self._index]

    async def async_set_native_value(self, value: float) -> None:
        self.runtime.probe_targets[self._index] = value
        self.async_write_ha_state()
        # let the alert manager re-evaluate right away
        self.coordinator.async_update_listeners()
        # and put it in the controller too, so it beeps by itself
        if self.coordinator.model.device_alarms:
            try:
                await self.coordinator.async_write_device_alarm(self._index, value)
            except HomeAssistantError as err:
                _LOGGER.debug(
                    "Probe %s target not written to the controller: %s", self._index + 1, err
                )


class DeviceAlarmNumber(InkbirdEntity, NumberEntity):
    """Probe alarm stored in the controller itself, so it beeps without Home Assistant.

    Only on models that keep probe alarms in the controller (ISC-027BW, ISC-007BW).
    Set 0 to switch the alarm off.
    """

    _attr_translation_key = "device_alarm"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 0
    _attr_native_max_value = 300
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, rt: InkbirdRuntime, index: int) -> None:
        super().__init__(rt, f"probe_{index + 1}_device_alarm")
        self._index = index
        self._attr_translation_placeholders = {"number": str(index + 1)}

    @property
    def native_value(self) -> float | None:
        value = self.coordinator.data.device_alarms_c[self._index]
        return 0 if value is None else round(value)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_write_device_alarm(self._index, None if value <= 0 else value)


class FixedFanSpeedNumber(InkbirdEntity, NumberEntity):
    """Fixed fan speed setting (ISC-007BW over Wi-Fi, Tuya DP 111). UNTESTED.

    Setting it switches the fan mode to "Fixed speed (no regulation)": the controller
    no longer regulates. Fan mode "Automatic" gives regulation back.
    """

    _attr_translation_key = "fixed_fan_speed"
    _attr_native_unit_of_measurement = "%"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "fixed_fan_speed")

    @property
    def available(self) -> bool:
        return self.coordinator.data.wifi_connected

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.fan_speed_setting

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_write_fan_speed(int(value))


class PitMarginNumber(InkbirdEntity, NumberEntity):
    """Pit margin: how far the pit may drift from its target before pit monitoring alerts.

    The same setting as Configure → Thresholds.
    """

    _attr_translation_key = "pit_margin"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 5
    _attr_native_max_value = 50
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "pit_margin")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> float:
        return float(self.runtime.entry.options.get(OPT_PIT_DEVIATION, DEFAULT_PIT_DEVIATION))

    async def async_set_native_value(self, value: float) -> None:
        self.runtime.update_options(self.hass, **{OPT_PIT_DEVIATION: round(value)})
