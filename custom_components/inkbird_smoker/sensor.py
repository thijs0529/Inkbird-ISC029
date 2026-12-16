"""Sensors for Inkbird smoker controllers."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import InkbirdConfigEntry, InkbirdRuntime
from .const import (
    DP_LIVE,
    DP_SETTINGS,
    MEAT_PROBES,
    SOURCE_BLUETOOTH,
    SOURCE_OFFLINE,
    SOURCE_WIFI,
)
from .entity import InkbirdEntity
from .overshoot import PHASES
from .protocol import _b64


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InkbirdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    rt = entry.runtime_data
    model = rt.coordinator.model
    meat = min(model.meat_probes, MEAT_PROBES)
    entities: list[SensorEntity] = [ProbeSensor(rt, 0)]
    entities += [ProbeSensor(rt, i) for i in range(1, meat + 1)]
    entities += [PitTargetSensor(rt), FanSpeedSensor(rt), SourceSensor(rt), RawSensor(rt)]
    # wireless probes 3 and 4 of the ISC-029BW (battery bytes 17/18)
    entities += [ProbeBatterySensor(rt, n - 3) for n in model.wireless if n in (3, 4)]
    entities += [ProbeEtaSensor(rt, i) for i in range(meat)]
    entities += [CookLogSensor(rt)]
    if model.anti_overshoot:
        entities.append(AntiOvershootSensor(rt))
    async_add_entities(entities)


class _TempSensor(InkbirdEntity, SensorEntity):
    # The controller reports Fahrenheit; Home Assistant converts to your units.
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.FAHRENHEIT
    _attr_suggested_display_precision = 1


class ProbeSensor(_TempSensor):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, rt: InkbirdRuntime, slot: int) -> None:
        super().__init__(rt, "pit" if slot == 0 else f"probe_{slot}")
        self._slot = slot
        if slot == 0:
            self._attr_translation_key = "pit"
        else:
            self._attr_translation_key = "probe"
            self._attr_translation_placeholders = {"number": str(slot)}

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.probes_f[self._slot]


class PitTargetSensor(_TempSensor):
    _attr_translation_key = "pit_target"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "pit_target")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.grill_target_f


class FanSpeedSensor(InkbirdEntity, SensorEntity):
    _attr_translation_key = "fan_speed"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "fan_speed")

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.fan_pct


class SourceSensor(InkbirdEntity, SensorEntity):
    _attr_translation_key = "source"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [SOURCE_BLUETOOTH, SOURCE_WIFI, SOURCE_OFFLINE]
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "source")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        return self.coordinator.data.source

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.coordinator.data
        return {
            "wifi_connected": d.wifi_connected,
            "bluetooth_connected": d.ble_connected,
            "bluetooth_address": self.coordinator.ble_address,
        }


class RawSensor(InkbirdEntity, SensorEntity):
    """Raw frames, to help decode the remaining fields. Disabled by default."""

    _attr_translation_key = "raw"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "raw")

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.raw_dps)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.coordinator.data
        attrs: dict[str, Any] = {}
        for dp, value in sorted(d.raw_dps.items(), key=lambda kv: int(kv[0])):
            if dp in (DP_LIVE, DP_SETTINGS):
                frame = _b64(str(value))
                attrs[f"dp_{dp}"] = frame.hex(" ") if frame else value
            elif isinstance(value, int) and not isinstance(value, bool):
                attrs[f"dp_{dp}"] = f"0x{value:08x}"
            else:
                attrs[f"dp_{dp}"] = value
        if d.raw_ble_live:
            attrs["ble_live"] = d.raw_ble_live.hex(" ")
        for short, raw in d.ble_raw.items():
            attrs[f"ble_{short}"] = raw.hex(" ")
        if d.settings_raw:
            attrs["settings"] = d.settings_raw.hex(" ")
        return attrs


class ProbeBatterySensor(InkbirdEntity, SensorEntity):
    """Battery level of wireless probe 3 or 4."""

    _attr_translation_key = "probe_battery"
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, rt: InkbirdRuntime, index: int) -> None:
        super().__init__(rt, f"probe_{index + 3}_battery")
        self._index = index
        self._attr_translation_placeholders = {"number": str(index + 3)}

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.probe_battery[self._index]


def _local(ts: float | None) -> str | None:
    if ts is None:
        return None
    return dt_util.as_local(dt_util.utc_from_timestamp(ts)).isoformat(timespec="minutes")


class ProbeEtaSensor(InkbirdEntity, SensorEntity):
    """Estimated time the probe reaches its target, from the rise over the last 20 minutes."""

    _attr_translation_key = "probe_eta"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:timer-sand"

    def __init__(self, rt: InkbirdRuntime, index: int) -> None:
        super().__init__(rt, f"probe_{index + 1}_eta")
        self._index = index
        self._attr_translation_placeholders = {"number": str(index + 1)}

    @property
    def native_value(self) -> datetime | None:
        eta = self.coordinator.analyzer.probes[self._index].eta
        if eta is None:
            return None
        # whole minutes, so the state does not change on every frame
        return dt_util.utc_from_timestamp(round(eta / 60) * 60)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"rise_per_hour": self.coordinator.analyzer.probes[self._index].rate_per_hour}


class CookLogSensor(InkbirdEntity, SensorEntity):
    """The running cook and the last 20 cooks. Stays available while the controller is off."""

    _attr_translation_key = "cook_log"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["cooking", "finished", "none"]
    _attr_icon = "mdi:notebook-outline"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "cook_log")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        an = self.coordinator.analyzer
        return "cooking" if an.cook else ("finished" if an.log else "none")

    @staticmethod
    def _fmt(rec: dict[str, Any]) -> dict[str, Any]:
        out = dict(rec)
        out["start"] = _local(rec.get("start"))
        if "end" in rec:
            out["end"] = _local(rec.get("end"))
        return out

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        an = self.coordinator.analyzer
        current = an.current_cook(time.time())
        return {
            "current": None if current is None else self._fmt(current),
            "last": self._fmt(an.log[0]) if an.log else None,
            "history": [self._fmt(r) for r in an.log],
        }


class AntiOvershootSensor(InkbirdEntity, SensorEntity):
    """Experimental anti-overshoot: current phase and what it learned."""

    _attr_translation_key = "anti_overshoot"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = PHASES
    _attr_icon = "mdi:chart-bell-curve-cumulative"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "anti_overshoot_phase")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        return self.coordinator.guard.phase

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.coordinator.guard.attributes()
