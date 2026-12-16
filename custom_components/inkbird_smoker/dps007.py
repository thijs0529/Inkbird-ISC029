"""ISC-007BW over Wi-Fi (Tuya data points). UNTESTED on real hardware.

DP map from tuya-local's device profile `inkbird_isc007bw_smokercontrol.yaml`
(make-all/tuya-local, MIT), product id s6xz314im2e1glep:

  101 pit temperature °C × 100      112 pit target °C
  102 probe 1 (meat) °C × 100       106 regulation 0 = off / 1 = on
  103 probe 2 (meat) °C × 100       111 fan speed 0-100 (setting)
  105 fan output %                  113/114/115 alarm pit / probe 1 / probe 2 °C
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

PRODUCT_ID = "s6xz314im2e1glep"
DP_LIST = [101, 102, 103, 105, 106, 108, 110, 111, 112, 113, 114, 115]

DP_PIT, DP_P1, DP_P2 = "101", "102", "103"
DP_FAN_OUT, DP_REGULATION, DP_FAN_SPEED, DP_TARGET = "105", "106", "111", "112"
DP_ALARMS = ("114", "115")  # meat probe 1, 2 (113 = pit alarm, not used)


def _temp(value: Any) -> float | None:
    """°C × 100 → °C; None when no probe (Tuya reports a negative or out-of-range value)."""
    if not isinstance(value, (int, float)):
        return None
    c = value / 100
    return None if c < -50 or c > 600 else c


@dataclass
class Update007:
    temps_c: dict[int, float | None] = field(default_factory=dict)  # slot 0 = pit, 1-2 = meat
    fan_pct: int | None = None
    fan_on: bool | None = None
    target_c: float | None = None
    fan_speed_setting: int | None = None
    alarms_c: dict[int, float | None] = field(default_factory=dict)  # meat index 0-1


def decode(dps: dict[str, Any]) -> Update007:
    up = Update007()
    for slot, dp in enumerate((DP_PIT, DP_P1, DP_P2)):
        if dp in dps:
            up.temps_c[slot] = _temp(dps[dp])
    if isinstance(dps.get(DP_FAN_OUT), int):
        up.fan_pct = dps[DP_FAN_OUT]
    if DP_REGULATION in dps:
        up.fan_on = bool(dps[DP_REGULATION])
    if isinstance(dps.get(DP_TARGET), (int, float)):
        up.target_c = float(dps[DP_TARGET])
    if isinstance(dps.get(DP_FAN_SPEED), int):
        up.fan_speed_setting = dps[DP_FAN_SPEED]
    for i, dp in enumerate(DP_ALARMS):
        if isinstance(dps.get(dp), (int, float)):
            up.alarms_c[i] = float(dps[dp]) or None  # 0 = off
    return up


def encode(
    *,
    fan_on: bool | None = None,
    target_c: float | None = None,
    alarm: tuple[int, float | None] | None = None,
    fan_speed: int | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if fan_on is not None:
        out[DP_REGULATION] = 1 if fan_on else 0
    if target_c is not None:
        out[DP_TARGET] = int(round(min(590, max(0, target_c))))
    if alarm is not None:
        index, celsius = alarm
        out[DP_ALARMS[index]] = 0 if celsius is None else int(round(min(590, max(0, celsius))))
    if fan_speed is not None:
        out[DP_FAN_SPEED] = int(min(100, max(0, fan_speed)))
    return out
