"""Model detection and the ISC-027BW / ISC-007BW Bluetooth frames."""

import importlib.util
import pathlib
import struct
import sys

PKG = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "inkbird_smoker"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, PKG / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


models = _load("models")
frames = _load("frames")


def test_detect_from_bluetooth_name():
    assert models.model_from_ble_name("ISC-029-BW").key == "isc029bw"
    assert models.model_from_ble_name("ISC-028-BW").key == "isc028bw"
    assert models.model_from_ble_name("S27").key == "isc027bw"
    assert models.model_from_ble_name("ISC-007BW").key == "isc007bw"
    assert models.model_from_ble_name("IBS-TH2") is None
    assert models.model_from_ble_name(None) is None


def test_detect_from_tuya_name():
    assert models.model_from_tuya_name("ISC-029-BW", "ISC-029-BW").key == "isc029bw"
    assert models.model_from_tuya_name("BBQ", "Inkbird ISC-028-BW").key == "isc028bw"
    assert models.model_from_tuya_name("Smart plug", "Socket") is None


def test_profiles():
    m = models.MODELS
    assert (
        m["isc029bw"].wifi and m["isc029bw"].wireless == (3, 4) and m["isc029bw"].meat_probes == 4
    )
    assert not m["isc027bw"].wifi and m["isc027bw"].device_alarms and m["isc027bw"].meat_probes == 3
    assert m["isc007bw"].wifi and m["isc007bw"].fixed_fan and m["isc007bw"].meat_probes == 2
    assert models.model_from_tuya_product("s6xz314im2e1glep").key == "isc007bw"
    assert models.get_model(None).key == models.DEFAULT_MODEL


def test_007_crc_matches_forum_example():
    # From the ISC-007BW forum thread: fan on, 10 %, unit °C -> CRC bytes 9b c8
    body = bytes([0x01, 0x00, 0x00, 0x00, 0x00, 0x01, 0x0A, 0, 0, 0, 0])
    assert frames.crc16_modbus(body).to_bytes(2, "little") == bytes([0x9B, 0xC8])


def test_007_fan_and_targets_roundtrip():
    base = bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x0A] + [0] * 13)
    on = frames.encode_007_fan(base, True)
    assert on[0] == 1 and on[1] == 1 and on[5] == 1 and on[6] == 0x0A
    assert frames.crc16_modbus(on[:11]).to_bytes(2, "little") == on[11:13]
    assert frames.decode_007_fan(on) is True
    t = frames.encode_007_targets(bytes(20), pit_target_c=110, alarms_c={0: 95, 1: None})
    dec = frames.decode_007_targets(t)
    assert dec.pit_target_c == 110 and dec.alarms_c == [95.0, None]
    assert frames.crc16_modbus(t[:11]).to_bytes(2, "little") == t[11:13]


def test_007_temps():
    data = struct.pack("<HHHB", 2300, 1500, 6000, 42) + bytes([1, 30]) + bytes(11)
    t = frames.decode_007_temps(data)
    assert t.probes_f == [230.0, 150.0, None] and t.fan_pct == 42


def test_027_temps_fan_targets():
    data = struct.pack("<HHHHB", 692, 6000, 682, 6000, 50) + bytes(11)
    t = frames.decode_027_temps(data)
    assert t.probes_f == [69.2, None, 68.2, None] and t.fan_pct == 50
    fan = frames.encode_027_fan(bytes(20), True)
    assert frames.decode_027_fan(fan) is True
    assert frames.crc16_modbus(fan[:18]).to_bytes(2, "little") == fan[18:20]
    tg = frames.encode_027_targets(bytes(20), pit_target_c=110, alarms_c={0: 70, 2: None})
    dec = frames.decode_027_targets(tg)
    assert dec.pit_target_c == 110.0 and dec.alarms_c[0] == 70.0 and dec.alarms_c[2] is None
    assert struct.unpack_from("<H", tg, 8)[0] == frames.F10_ALARM_OFF


def test_model_label_and_icons():
    messages = _load("messages")
    m029 = models.model_from_ble_name("ISC-029-BW")
    en = messages.model_label("en", m029)
    assert en.startswith("ISC-029BW · Bluetooth + Wi-Fi · 4 probes (2 wireless)")
    assert "tested" in en
    nl = messages.model_label("nl", models.model_from_ble_name("S27"))
    assert nl.startswith("ISC-027BW") and "experimenteel" in nl.lower()
    # every icon in icons.json belongs to a translated entity
    import json

    icons = json.loads((PKG / "icons.json").read_text())["entity"]
    names = json.loads((PKG / "translations" / "en.json").read_text())["entity"]
    for platform, keys in icons.items():
        for key in keys:
            assert key in names[platform], f"{platform}.{key}"


def test_presets_list_round_trip():
    presets = _load("presets")
    text = "Brisket: 120 / 95\n# Ribs: 110 / 92\nnonsense\nKip: 180 / 75"
    lines = presets.preset_lines(text)
    assert lines == [
        ("Brisket: 120 / 95", True),
        ("Ribs: 110 / 92", False),
        ("Kip: 180 / 75", True),
    ]
    assert [p.name for p in presets.parse_presets(text)] == ["Brisket", "Kip"]  # Ribs is off
    assert presets.preset_lines(presets.join_lines(lines)) == lines
    assert presets.is_valid("Pulled pork: 110 / 93") and not presets.is_valid("Pulled pork")
