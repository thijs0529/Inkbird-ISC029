"""Bluetooth frames of the ISC-027BW and ISC-007BW (pure Python, no HA imports).

ISC-027BW (from github.com/777Timo/inkbird-ble-ha, MIT):
  FFF2 (20 B, read/notify)  bytes 0-7  4x uint16 LE °F x10: pit, probe 1-3
                            byte 8     fan speed %
  FFF1 (20 B, read/write)   byte 0     fan on (1) / off (0), byte 6 fan speed %
                            bytes 18-19 CRC16/Modbus over bytes 0-17 (LE)
  FFF3 (20 B, read/write)   bytes 0-1  pit target °F x10
                            bytes 4-9  alarm probe 1-3 °F x10, 0xFFFE = off
                            bytes 18-19 CRC16/Modbus over bytes 0-17 (LE)

ISC-007BW (from the Home Assistant community forum thread 598855):
  FFF6 (notify)             bytes 0-5  3x uint16 LE °F x10: pit, probe 1, probe 2
                            byte 6     fan speed %, bytes 7-8 timer h/m
  FFF1 (write/read)         byte 0 fan on, 1 auto mode, 2 timer on, 3-4 timer h/m,
                            5 unit (1 = °C), 6 fan speed %, 7 BBQ type,
                            bytes 11-12 CRC16/Modbus over bytes 0-10 (LE)
  FFF3 (write/read)         bytes 0-2 probe corrections (int8),
                            bytes 3-4 pit target °C, bytes 5-10 alarm pit / probe 1 / probe 2 °C,
                            bytes 11-12 CRC16/Modbus over bytes 0-10 (LE)
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

F10_NONE = 6000          # "no probe" (600.0 °F)
F10_ALARM_OFF = 0xFFFE   # ISC-027BW: alarm disabled


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def _with_crc(payload: bytearray, end: int) -> bytes:
    struct.pack_into("<H", payload, end, crc16_modbus(bytes(payload[:end])))
    return bytes(payload)


def _f10(value: int) -> float | None:
    return value / 10 if 0 < value < F10_NONE else None


def c_to_f10(celsius: float) -> int:
    return round((celsius * 9 / 5 + 32) * 10)


def _raw_c(raw: int) -> float | None:
    """°F x10 from the controller -> °C, None for 'no value'."""
    return round((raw / 10 - 32) * 5 / 9, 1) if 0 < raw < F10_NONE else None


@dataclass
class Temps:
    """Pit + meat probes in °F (None = no probe) and fan speed."""

    probes_f: list[float | None] = field(default_factory=list)
    fan_pct: int | None = None


@dataclass
class Targets:
    """Pit target and controller-side probe alarms, all in °C."""

    pit_target_c: float | None = None
    alarms_c: list[float | None] = field(default_factory=list)  # per meat probe


# --- ISC-027BW ----------------------------------------------------------------
def decode_027_temps(data: bytes) -> Temps | None:
    if len(data) < 9:
        return None
    probes = [_f10(struct.unpack_from("<H", data, i * 2)[0]) for i in range(4)]
    return Temps(probes_f=probes, fan_pct=data[8] if data[8] <= 100 else None)


def decode_027_fan(data: bytes) -> bool | None:
    return bool(data[0]) if len(data) >= 20 else None


def encode_027_fan(base: bytes, on: bool) -> bytes:
    payload = bytearray(base[:20].ljust(20, b"\0"))
    payload[0] = 1 if on else 0
    return _with_crc(payload, 18)


def decode_027_targets(data: bytes) -> Targets | None:
    if len(data) < 20:
        return None
    target = struct.unpack_from("<H", data, 0)[0]
    alarms: list[float | None] = []
    for i in range(3):
        raw = struct.unpack_from("<H", data, 4 + i * 2)[0]
        alarms.append(None if raw == F10_ALARM_OFF else _raw_c(raw))
    return Targets(pit_target_c=_raw_c(target), alarms_c=alarms)


def encode_027_targets(
    base: bytes,
    *,
    pit_target_c: float | None = None,
    alarms_c: dict[int, float | None] | None = None,
) -> bytes:
    """alarms_c: {meat probe index 0-2: °C or None (= off)}."""
    payload = bytearray(base[:20].ljust(20, b"\0"))
    if pit_target_c is not None:
        struct.pack_into("<H", payload, 0, max(680, min(5720, c_to_f10(pit_target_c))))
    for idx, value in (alarms_c or {}).items():
        if 0 <= idx < 3:
            raw = F10_ALARM_OFF if value is None else max(680, min(5720, c_to_f10(value)))
            struct.pack_into("<H", payload, 4 + idx * 2, raw)
    return _with_crc(payload, 18)


# --- ISC-007BW ----------------------------------------------------------------
def decode_007_temps(data: bytes) -> Temps | None:
    if len(data) < 7:
        return None
    probes = [_f10(struct.unpack_from("<H", data, i * 2)[0]) for i in range(3)]
    return Temps(probes_f=probes, fan_pct=data[6] if data[6] <= 100 else None)


def decode_007_fan(data: bytes) -> bool | None:
    return bool(data[0]) if len(data) >= 13 else None


def encode_007_fan(base: bytes, on: bool) -> bytes:
    """Fan on in automatic mode (the controller regulates towards the target)."""
    payload = bytearray(base[:20].ljust(20, b"\0"))
    payload[0] = 1 if on else 0
    if on:
        payload[1] = 1  # automatic mode
    return _with_crc(payload, 11)


def decode_007_targets(data: bytes) -> Targets | None:
    if len(data) < 13:
        return None
    target = struct.unpack_from("<H", data, 3)[0]
    alarms = [struct.unpack_from("<H", data, 5 + i * 2)[0] for i in range(3)]
    return Targets(
        pit_target_c=float(target) if 0 < target < 400 else None,
        # alarm 0 belongs to the pit probe; 1 and 2 to meat probe 1 and 2
        alarms_c=[float(a) if 0 < a < 400 else None for a in alarms[1:]],
    )


def encode_007_targets(
    base: bytes,
    *,
    pit_target_c: float | None = None,
    alarms_c: dict[int, float | None] | None = None,
) -> bytes:
    """alarms_c: {meat probe index 0-1: °C or None (= off)}."""
    payload = bytearray(base[:20].ljust(20, b"\0"))
    if pit_target_c is not None:
        struct.pack_into("<H", payload, 3, max(0, min(399, round(pit_target_c))))
    for idx, value in (alarms_c or {}).items():
        if 0 <= idx < 2:
            struct.pack_into("<H", payload, 7 + idx * 2, 0 if value is None else round(value))
    return _with_crc(payload, 11)
