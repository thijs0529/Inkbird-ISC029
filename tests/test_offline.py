"""Tests that run without Home Assistant: protocol + presets, on real captured frames."""

import base64
import importlib.util
import pathlib
import sys

BASE = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "inkbird_smoker"


def load(name):
    spec = importlib.util.spec_from_file_location(name, BASE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


p = load("protocol")
pr = load("presets")

# Frames captured from a real ISC-029BW (Tuya DP 102), regulation off / on
SETTINGS_OFF = base64.b64decode(
    "AAAAAAAAAAABAADKCAwXDBcMFwIIAggAAAAAAAAAAAAAAAAAAAAAAAAAAAEBAQAAAAAAAAAAAAgBAbIHAAAIAQGyBwAACAEBsgcAAAgBAbIHAAAIAQGyBwAAAAABAZ4bCBAmICAJCRAmIL7uwDjBpAEEAAAAAABzkA=="
)
SETTINGS_ON = base64.b64decode(
    "AQAAAAAAAAABAADKCAwXDBcMFwIIAggAAAAAAAAAAAAAAAAAAAAAAAAAAAEBAQAAAAAAAAAAAAgBAbIHAAAIAQGyBwAACAEBsgcAAAgBAbIHAAAIAQGyBwAAAAABAZ4bCBAmICAJCRAmIL7uwDjBpAEEAAAAAABikQ=="
)
# Bluetooth FFF2 notification (pit 20.2 °C, regulation on, fan 100 %)
LIVE = bytes.fromhex("ab02cf02701770177017640100ca08010164640101001000 00ff36".replace(" ", ""))


def test_live_frames():
    f = LIVE
    live = p.decode_live_bytes(f)
    assert live and live.fan_pct == 100 and live.fan_on
    assert round((live.probes_f[0] - 32) / 1.8, 1) == 20.2
    assert p.decode_live_bytes(f[:-1] + bytes([f[-1] ^ 1])) is None  # bad CRC rejected


# Real frame while wireless probe 4 was charging (49 %) and probe 3 was full
LIVE_CHARGING = bytes.fromhex(
    "5303701770177017701700000 0ca080101643101010018000054f5".replace(" ", "")
)


# Real frames: probe 3 in the charger and probe 4 out (25.7 °C); both in the charger
LIVE_P4_OUT = bytes.fromhex(
    "70177017701770170e03ff0000fc0801016464010000 1c00007f2f".replace(" ", "")
)
LIVE_BOTH_DOCKED = bytes.fromhex(
    "70177017701770177017ff0000fc0801016464010100 1c00000c58".replace(" ", "")
)


def test_probe_docked():
    out = p.decode_live_bytes(LIVE_P4_OUT)
    assert out.probe_docked == [True, False] and round((out.probes_f[4] - 32) / 1.8, 1) == 25.7
    assert p.decode_live_bytes(LIVE_BOTH_DOCKED).probe_docked == [True, True]


def test_probe_battery():
    assert p.decode_live_bytes(LIVE).probe_battery == [100, 100]
    assert p.decode_live_bytes(LIVE_CHARGING).probe_battery == [100, 49]


def test_settings_roundtrip():
    assert p.decode_settings_bytes(SETTINGS_OFF) is not None
    assert (
        p.encode_settings(SETTINGS_OFF, fan_on=True) == SETTINGS_ON
    )  # matches the controller's own frame
    t = p.encode_settings(SETTINGS_OFF, grill_target_f10=p.c_to_f10(115))
    s = p.decode_settings_bytes(t)
    assert s and round((s.grill_target_f - 32) / 1.8) == 115


def test_presets():
    got = pr.parse_presets(
        "Brisket wrap: 110 / 70\nbad line\nKip: 150/74\nBrisket wrap: 1 / 2\nRibs: 121,5 / 93"
    )
    assert [(x.name, x.pit, x.core) for x in got] == [
        ("Brisket wrap", 110, 70),
        ("Kip", 150, 74),
        ("Ribs", 121.5, 93),
    ]


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
