"""Decoder for the Inkbird ISC-029BW Tuya datapoints.

All multi-byte values are little endian. Temperatures are degrees
Fahrenheit x 10. A value of 6000 (0x1770) or more means "no probe".
Every binary frame ends with a CRC16/Modbus over the preceding bytes,
stored little endian (same scheme as the ISC-027BW BLE protocol).

DP 101 (27 bytes, live data):
    0-9    5x uint16  probe temperatures (F x 10)
    10     uint8      fan output % (0-100, 0xFF = no fan / unknown)
    11     uint8      fan on (1) / off (0)
    12     uint8      unknown
    13-14  uint16     grill target temperature (F x 10)
    15-24             unknown status bytes
    25-26  uint16     CRC16/Modbus

Over Bluetooth the same frames arrive as notifications on service FFF0:
    FFF2 = live frame (DP 101), FFF5 = settings frame (DP 102).

DP 102 (121 bytes, settings) - this frame is also used to WRITE settings:
    0      uint8      fan switch (1 = on, 0 = off)
    11-12  uint16     grill target temperature (F x 10)
    13-14  uint16     pit high limit (F x 10, 5900 = off)
    15-22  4x uint16  probe 1-4 target (F x 10, 5900 = off): the controller beeps and
                      flashes the probe when it is reached
    9, 23-26          alarm state (set by the controller when a target is reached)
    119-120 uint16    CRC16/Modbus
    (rest unknown, exposed raw for further reverse engineering)
"""

from __future__ import annotations

import base64
import binascii
import struct
from dataclasses import dataclass, field

NO_PROBE_THRESHOLD = 6000
LIVE_LEN = 27
SETTINGS_LEN = 121


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def _b64(value: str) -> bytes | None:
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError, TypeError):
        return None


def _crc_ok(frame: bytes) -> bool:
    return crc16_modbus(frame[:-2]) == struct.unpack_from("<H", frame, len(frame) - 2)[0]


def _temp(raw: int) -> float | None:
    if raw >= NO_PROBE_THRESHOLD or raw == 0:
        return None
    return raw / 10.0


@dataclass
class LiveData:
    probes_f: list[float | None]
    grill_target_f: float | None
    fan_pct: int | None
    fan_on: bool
    raw: bytes = field(repr=False)
    # Battery % of the wireless probes 3 and 4 (bytes 17 and 18)
    probe_battery: list[int | None] = field(default_factory=lambda: [None, None])
    # Wireless probes 3 and 4 in the controller's charger (bytes 19 and 20 == 1)
    probe_docked: list[bool | None] = field(default_factory=lambda: [None, None])


PROBE_TARGETS = 15  # probe 1-4 targets in the settings frame, uint16 F x 10 each
TARGET_OFF = 5900
ALARM_ARMED = 9  # bit per probe: armed (the controller clears it after it has beeped)
ARM_BITS = {0: 0x40}  # probe 1 confirmed; the others still to find


@dataclass
class SettingsData:
    grill_target_f: float | None
    fan_on: bool
    raw: bytes = field(repr=False)
    # target (F) per meat probe 1-4 stored in the controller (it beeps), None = off
    alarms_f: list[float | None] = field(default_factory=lambda: [None] * 4)


def c_to_f10(celsius: float) -> int:
    return round((celsius * 9 / 5 + 32) * 10)


def encode_settings(
    base: bytes,
    *,
    fan_on: bool | None = None,
    grill_target_f10: int | None = None,
    alarms_f10: dict[int, int | None] | None = None,
) -> bytes:
    """Return a copy of a settings frame with the given fields changed and a fresh CRC."""
    if len(base) != SETTINGS_LEN:
        raise ValueError("invalid settings frame")
    frame = bytearray(base)
    if fan_on is not None:
        frame[0] = 1 if fan_on else 0
    if grill_target_f10 is not None:
        struct.pack_into("<H", frame, 11, grill_target_f10)
    for index, value in (alarms_f10 or {}).items():  # index = meat probe 0-3
        struct.pack_into(
            "<H", frame, PROBE_TARGETS + 2 * index, TARGET_OFF if value is None else value
        )
        if bit := ARM_BITS.get(index):
            frame[ALARM_ARMED] = (
                frame[ALARM_ARMED] & ~bit if value is None else frame[ALARM_ARMED] | bit
            )
    struct.pack_into("<H", frame, SETTINGS_LEN - 2, crc16_modbus(bytes(frame[:-2])))
    return bytes(frame)


def decode_live(value: str) -> LiveData | None:
    """Decode DP 101 (base64 string from Wi-Fi)."""
    return decode_live_bytes(_b64(value))


def decode_live_bytes(frame: bytes | None) -> LiveData | None:
    """Decode a live frame (Wi-Fi DP 101 or BLE characteristic FFF2)."""
    if not frame or len(frame) != LIVE_LEN or not _crc_ok(frame):
        return None
    temps = struct.unpack_from("<5H", frame, 0)
    target = struct.unpack_from("<H", frame, 13)[0]
    fan_pct = frame[10]
    battery = [b if b <= 100 else None for b in (frame[17], frame[18])]
    docked = [frame[19] == 1, frame[20] == 1]
    return LiveData(
        probes_f=[_temp(t) for t in temps],
        grill_target_f=_temp(target),
        fan_pct=fan_pct if fan_pct <= 100 else None,
        fan_on=frame[11] == 1,
        raw=frame,
        probe_battery=battery,
        probe_docked=docked,
    )


def decode_settings(value: str) -> SettingsData | None:
    """Decode DP 102 (base64 string from Wi-Fi)."""
    return decode_settings_bytes(_b64(value))


def decode_settings_bytes(frame: bytes | None) -> SettingsData | None:
    """Decode a settings frame (Wi-Fi DP 102 or BLE characteristic FFF5)."""
    if not frame or len(frame) != SETTINGS_LEN or not _crc_ok(frame):
        return None
    target = struct.unpack_from("<H", frame, 11)[0]
    alarms: list[float | None] = []
    for index in range(4):
        raw = struct.unpack_from("<H", frame, PROBE_TARGETS + 2 * index)[0]
        alarms.append(None if raw >= TARGET_OFF else _temp(raw))
    return SettingsData(
        grill_target_f=_temp(target), fan_on=frame[0] == 1, raw=frame, alarms_f=alarms
    )
