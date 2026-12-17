"""Inkbird smoker controllers (ISC-007BW, ISC-027BW, ISC-028BW, ISC-029BW)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr

from .alerts import AlertManager
from .const import CONF_AREA_ID, DEFAULT_PRESETS, DOMAIN, MANUFACTURER, MEAT_PROBES, OPT_PRESETS
from .coordinator import InkbirdCoordinator
from .migrations import migrate
from .presets import Preset, parse_presets
from .repairs import Repairs

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.TODO,
]


@dataclass
class InkbirdRuntime:
    coordinator: InkbirdCoordinator
    presets: list[Preset]
    probe_targets: list[float | None] = field(default_factory=lambda: [None] * MEAT_PROBES)
    alerts_enabled: bool = True
    stop_when_done: bool = False  # regulation off once every probe reached its target
    preset: str | None = None
    alerts: AlertManager | None = None
    skip_reload: bool = False
    entry: ConfigEntry | None = None

    def update_options(self, hass: HomeAssistant, **changes: Any) -> None:
        """Change options from an entity (dashboard) without reloading the integration."""
        assert self.entry is not None
        self.skip_reload = True
        hass.config_entries.async_update_entry(
            self.entry, options={**self.entry.options, **changes}
        )
        if OPT_PRESETS in changes:
            self.presets = parse_presets(changes[OPT_PRESETS])
        self.coordinator.async_update_listeners()


type InkbirdConfigEntry = ConfigEntry[InkbirdRuntime]


async def async_migrate_entry(hass: HomeAssistant, entry: InkbirdConfigEntry) -> bool:
    """Bring settings from an older version up to date (see migrations.py)."""
    result = migrate(entry.version, entry.minor_version, dict(entry.data), dict(entry.options))
    if result is None:
        _LOGGER.error(
            "This Inkbird setup was made by a newer version of the integration; please update"
        )
        return False
    data, options, version, minor = result
    hass.config_entries.async_update_entry(
        entry, data=data, options=options, version=version, minor_version=minor
    )
    _LOGGER.debug("Migrated config entry to %s.%s", version, minor)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: InkbirdConfigEntry) -> bool:
    coordinator = InkbirdCoordinator(hass, entry)
    runtime = InkbirdRuntime(
        coordinator=coordinator,
        presets=parse_presets(entry.options.get(OPT_PRESETS, DEFAULT_PRESETS)),
    )
    coordinator.targets_fn = lambda: list(runtime.probe_targets)
    coordinator.preset_fn = lambda: runtime.preset
    runtime.entry = entry
    runtime.alerts = AlertManager(hass, entry, runtime)
    entry.runtime_data = runtime

    _place_device(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await coordinator.async_start()
    runtime.alerts.start()
    repairs = Repairs(hass, entry)
    entry.async_on_unload(coordinator.async_add_listener(repairs.update))
    entry.async_on_unload(repairs.clear)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


def _place_device(
    hass: HomeAssistant, entry: InkbirdConfigEntry, coordinator: InkbirdCoordinator
) -> None:
    """Create the device in the area chosen during setup, before any entity exists.

    Home Assistant puts the area in front of new entity IDs, so they come out as e.g.
    sensor.backyard_inkbird_isc_029bw_pit straight away instead of changing later.
    """
    area_id = entry.data.get(CONF_AREA_ID)
    if not area_id or ar.async_get(hass).async_get_area(area_id) is None:
        return
    devices = dr.async_get(hass)
    device = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, coordinator.device_id)},
        manufacturer=MANUFACTURER,
        model=coordinator.model.name,
        name=f"Inkbird {coordinator.model.name}",
    )
    if device.area_id is None:
        devices.async_update_device(device.id, area_id=area_id)
    # only once: later moves are the user's choice
    hass.config_entries.async_update_entry(
        entry, data={k: v for k, v in entry.data.items() if k != CONF_AREA_ID}
    )


async def _async_options_updated(hass: HomeAssistant, entry: InkbirdConfigEntry) -> None:
    runtime = entry.runtime_data
    if runtime.skip_reload:  # changed from the dashboard: already applied
        runtime.skip_reload = False
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: InkbirdConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        runtime = entry.runtime_data
        if runtime.alerts:
            await runtime.alerts.async_stop()
        await runtime.coordinator.async_stop()
    return unloaded
