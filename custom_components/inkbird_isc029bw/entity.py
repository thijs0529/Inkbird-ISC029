"""Base entity for the Inkbird ISC-029BW."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import InkbirdCoordinator

if TYPE_CHECKING:
    from . import InkbirdRuntime


class InkbirdEntity(CoordinatorEntity[InkbirdCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, runtime: InkbirdRuntime, key: str) -> None:
        super().__init__(runtime.coordinator)
        self.runtime = runtime
        self._attr_unique_id = f"{runtime.coordinator.device_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, runtime.coordinator.device_id)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name="Inkbird ISC-029BW",
        )

    @property
    def available(self) -> bool:
        return self.coordinator.data.available
