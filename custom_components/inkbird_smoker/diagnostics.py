"""Download diagnostics: everything needed to confirm or fix a model profile.

Settings → Devices & services → Inkbird Smoker Controller → ⋮ → Download diagnostics.
The local key, Tuya keys, IP and Bluetooth address are removed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import (
    CONF_BLE_ADDRESS,
    CONF_DEVICE_ID,
    CONF_LOCAL_KEY,
    CONF_TUYA_ACCESS_ID,
    CONF_TUYA_ACCESS_SECRET,
    CONF_USER_CODE,
    OPT_LIVE_ACTIVITY_TARGET,
    OPT_NOTIFY_TARGETS,
)

if TYPE_CHECKING:
    from . import InkbirdConfigEntry

TO_REDACT = {
    CONF_LOCAL_KEY,
    CONF_HOST,
    CONF_DEVICE_ID,
    CONF_BLE_ADDRESS,
    CONF_TUYA_ACCESS_ID,
    CONF_TUYA_ACCESS_SECRET,
    CONF_USER_CODE,
    OPT_NOTIFY_TARGETS,
    OPT_LIVE_ACTIVITY_TARGET,
    "unique_id",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: InkbirdConfigEntry
) -> dict[str, Any]:
    rt = entry.runtime_data
    c = rt.coordinator
    d = c.data
    return {
        "entry": {
            "version": f"{entry.version}.{entry.minor_version}",
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "model": {
            "key": c.model.key,
            "name": c.model.name,
            "family": c.model.family,
            "experimental": c.model.experimental,
        },
        "connection": {
            "wifi_configured": c.has_wifi,
            "wifi_connected": d.wifi_connected,
            "bluetooth_connected": d.ble_connected,
            "source": d.source,
        },
        "state": {
            "probes_c": [d.probe_c(i) for i in range(len(d.probes_f))],
            "pit_target_c": d.grill_target_c,
            "regulation": d.fan_on,
            "fan_output_pct": d.fan_pct,
            "fan_mode": c.fan_mode if c.has_fan_mode else None,
            "fan_speed_setting": d.fan_speed_setting,
            "device_alarms_c": d.device_alarms_c,
            "probe_battery": d.probe_battery,
            "probe_docked": d.probe_docked,
        },
        "raw": {
            "wifi_dps": d.raw_dps,
            "bluetooth": {k: v.hex() for k, v in d.ble_raw.items()},
            "bluetooth_live": d.raw_ble_live.hex() if d.raw_ble_live else None,
            "settings_frame": d.settings_raw.hex() if d.settings_raw else None,
        },
        "cook": {
            "anti_overshoot": c.guard.attributes() if c.model.anti_overshoot else None,
            "probe_targets_c": rt.probe_targets,
            "preset": rt.preset,
        },
    }
