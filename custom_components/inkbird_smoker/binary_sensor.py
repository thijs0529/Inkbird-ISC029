"""Binary sensors for Inkbird smoker controllers."""

from __future__ import annotations

import time
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import InkbirdConfigEntry, InkbirdRuntime
from .const import MEAT_PROBES
from .entity import InkbirdEntity

PARALLEL_UPDATES = 0  # data comes from the coordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InkbirdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    rt = entry.runtime_data
    model = rt.coordinator.model
    meat = min(model.meat_probes, MEAT_PROBES)
    async_add_entities(
        [OnlineSensor(rt), LidOpenSensor(rt)]
        + [StallSensor(rt, i) for i in range(meat)]
        + [ProbeDockedSensor(rt, n - 3) for n in model.wireless if n in (3, 4)]
    )


class OnlineSensor(InkbirdEntity, BinarySensorEntity):
    _attr_translation_key = "online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "online")

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.available


class StallSensor(InkbirdEntity, BinarySensorEntity):
    """Meat probe in the stall: 60-80 °C and under 2 °C rise in 30 minutes."""

    _attr_translation_key = "probe_stall"

    def __init__(self, rt: InkbirdRuntime, index: int) -> None:
        super().__init__(rt, f"probe_{index + 1}_stall")
        self._index = index
        self._attr_translation_placeholders = {"number": str(index + 1)}

    @property
    def is_on(self) -> bool:
        return self.coordinator.analyzer.probes[self._index].stalled

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        p = self.coordinator.analyzer.probes[self._index]
        since = p.stall_since
        return {
            "since": None
            if since is None
            else dt_util.as_local(dt_util.utc_from_timestamp(since)).isoformat(timespec="minutes"),
            "stall_minutes_this_cook": round(p.stall_total(time.time()) / 60),
        }


class LidOpenSensor(InkbirdEntity, BinarySensorEntity):
    """Lid opened: pit dropped 10 °C or more within 3 minutes, until it has recovered."""

    _attr_translation_key = "lid_open"
    _attr_device_class = BinarySensorDeviceClass.OPENING

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "lid_open")

    @property
    def is_on(self) -> bool:
        return self.coordinator.analyzer.lid_open


class ProbeDockedSensor(InkbirdEntity, BinarySensorEntity):
    """Wireless probe 3 or 4 sits in the controller's charger."""

    _attr_translation_key = "probe_docked"
    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, rt: InkbirdRuntime, index: int) -> None:
        super().__init__(rt, f"probe_{index + 3}_docked")
        self._index = index
        self._attr_translation_placeholders = {"number": str(index + 3)}

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.probe_docked[self._index]
