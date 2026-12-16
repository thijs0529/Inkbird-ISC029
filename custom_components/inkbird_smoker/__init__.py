"""Inkbird smoker controllers (ISC-007BW, ISC-027BW, ISC-028-BW, ISC-029BW)."""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .alerts import AlertManager
from .const import DEFAULT_PRESETS, MEAT_PROBES, OPT_PRESETS
from .coordinator import InkbirdCoordinator
from .presets import Preset, parse_presets

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.BUTTON,
]


@dataclass
class InkbirdRuntime:
    coordinator: InkbirdCoordinator
    presets: list[Preset]
    probe_targets: list[float | None] = field(default_factory=lambda: [None] * MEAT_PROBES)
    alerts_enabled: bool = True
    preset: str | None = None
    alerts: AlertManager | None = None


type InkbirdConfigEntry = ConfigEntry[InkbirdRuntime]


async def async_setup_entry(hass: HomeAssistant, entry: InkbirdConfigEntry) -> bool:
    coordinator = InkbirdCoordinator(hass, entry)
    runtime = InkbirdRuntime(
        coordinator=coordinator,
        presets=parse_presets(entry.options.get(OPT_PRESETS, DEFAULT_PRESETS)),
    )
    coordinator.targets_fn = lambda: list(runtime.probe_targets)
    coordinator.preset_fn = lambda: runtime.preset
    runtime.alerts = AlertManager(hass, entry, runtime)
    entry.runtime_data = runtime

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await coordinator.async_start()
    runtime.alerts.start()
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: InkbirdConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: InkbirdConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        runtime = entry.runtime_data
        if runtime.alerts:
            await runtime.alerts.async_stop()
        await runtime.coordinator.async_stop()
    return unloaded
