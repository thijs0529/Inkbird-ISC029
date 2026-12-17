"""Switches: controller regulation (fan) and alerts on/off."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import InkbirdConfigEntry, InkbirdRuntime
from .const import ALERT_KINDS, OPT_ALERT_KINDS
from .entity import InkbirdEntity

PARALLEL_UPDATES = 1  # one write to the controller at a time


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InkbirdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    rt = entry.runtime_data
    entities: list[SwitchEntity] = [
        AlertsSwitch(rt),
        PitMonitoringSwitch(rt),
        LiveActivitySwitch(rt),
        StopWhenDoneSwitch(rt),
    ]
    if not rt.coordinator.has_fan_mode:
        # models without a fixed fan speed: automatic regulation on/off
        entities.insert(0, RegulationSwitch(rt))
    if rt.coordinator.model.anti_overshoot:
        entities.append(AntiOvershootSwitch(rt))
    async_add_entities(entities)


class RegulationSwitch(InkbirdEntity, SwitchEntity):
    """Start/stop the controller's own pit regulation.

    The Inkbird decides when and how hard the fan blows to reach the pit
    target; Home Assistant only switches that regulation on or off.
    """

    _attr_translation_key = "regulation"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "regulation")

    @property
    def available(self) -> bool:
        # grey instead of a switch that only throws an error
        return super().available and self.coordinator.can_write_settings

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


class AntiOvershootSwitch(InkbirdEntity, SwitchEntity, RestoreEntity):
    """Experimental: Home Assistant steers the pit target to avoid overshoot."""

    _attr_translation_key = "anti_overshoot"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "anti_overshoot")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None and last.state == "on":
            target = last.attributes.get("requested_target")
            if target is not None:
                self.coordinator.guard.target = float(target)
            self.coordinator.guard.set_enabled(True)

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.guard.enabled

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"requested_target": self.coordinator.guard.target}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_anti_overshoot(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_anti_overshoot(False)


class PitMonitoringSwitch(InkbirdEntity, SwitchEntity):
    """Pit monitoring: alert when the pit drifts more than the pit margin from its target.

    The same setting as the "pit" box in Configure → Alert types.
    """

    _attr_translation_key = "pit_monitoring"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "pit_monitoring")

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return "pit" in self.runtime.entry.options.get(OPT_ALERT_KINDS, ALERT_KINDS)

    def _set(self, on: bool) -> None:
        kinds = [
            k for k in self.runtime.entry.options.get(OPT_ALERT_KINDS, ALERT_KINDS) if k != "pit"
        ]
        if on:
            kinds.append("pit")
        kinds = [k for k in ALERT_KINDS if k in kinds]  # keep the usual order
        self.runtime.update_options(self.hass, **{OPT_ALERT_KINDS: kinds})

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._set(False)


class LiveActivitySwitch(InkbirdEntity, SwitchEntity, RestoreEntity):
    """Shows whether the Live Activity runs; follows the cook by itself.

    Switching it off by hand pauses it: it won't start again by itself until you switch it on.
    """

    _attr_translation_key = "live_activity"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "live_activity")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is not None and last.attributes.get("paused") and self.runtime.alerts:
            self.runtime.alerts.live_paused = True

    @property
    def available(self) -> bool:
        return bool(self.runtime.alerts and self.runtime.alerts.live_available)

    @property
    def is_on(self) -> bool:
        return bool(self.runtime.alerts and self.runtime.alerts.live_on)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"paused": bool(self.runtime.alerts and self.runtime.alerts.live_paused)}

    async def async_turn_on(self, **kwargs: Any) -> None:
        if self.runtime.alerts:
            self.runtime.alerts.set_live(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        if self.runtime.alerts:
            self.runtime.alerts.set_live(False)
        self.async_write_ha_state()


class StopWhenDoneSwitch(InkbirdEntity, SwitchEntity, RestoreEntity):
    """Switch automatic regulation off once every probe with a target has reached it."""

    _attr_translation_key = "stop_when_done"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "stop_when_done")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self.runtime.stop_when_done = last.state == "on"

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.runtime.stop_when_done

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.runtime.stop_when_done = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.runtime.stop_when_done = False
        self.async_write_ha_state()
