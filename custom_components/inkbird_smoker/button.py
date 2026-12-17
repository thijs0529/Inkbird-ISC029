"""Button to acknowledge (stop) a repeating "probe done" alarm."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import InkbirdConfigEntry, InkbirdRuntime
from .entity import InkbirdEntity

PARALLEL_UPDATES = 1  # one write to the controller at a time


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InkbirdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([StopAlarmButton(entry.runtime_data)])


class StopAlarmButton(InkbirdEntity, ButtonEntity):
    _attr_translation_key = "stop_alarm"

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "stop_alarm")

    @property
    def available(self) -> bool:
        return True

    async def async_press(self) -> None:
        if self.runtime.alerts:
            self.runtime.alerts.stop_alarms(pressed=True)
