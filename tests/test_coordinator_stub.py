"""Coordinator frame handling and writes per model, with a minimal stand-in for Home Assistant.

Home Assistant itself is not needed: the few pieces the coordinator imports are
replaced by tiny stubs, so the per-model logic can be tested anywhere.
"""

import asyncio
import pathlib
import struct
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1] / "custom_components"


def _stub_homeassistant():
    if "homeassistant" in sys.modules and getattr(sys.modules["homeassistant"], "_stub", False):
        return
    def mod(name, **attrs):
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
        return m

    class HomeAssistantError(Exception):
        pass

    class DataUpdateCoordinator:
        def __init__(self, hass, logger, name=None, config_entry=None):
            self.hass = hass
            self.updates = 0

        def __class_getitem__(cls, item):
            return cls

        def async_set_updated_data(self, data):
            self.data = data
            self.updates += 1

        def async_update_listeners(self):
            pass

    class Store:
        def __init__(self, *a, **k):
            pass

        async def async_load(self):
            return None

        async def async_save(self, data):
            pass

        def async_delay_save(self, fn, delay):
            pass

    ha = mod("homeassistant")
    ha._stub = True
    mod("homeassistant.config_entries", ConfigEntry=object)
    mod("homeassistant.const", CONF_HOST="host")
    mod("homeassistant.core", HomeAssistant=object, callback=lambda f: f, CALLBACK_TYPE=object)
    mod("homeassistant.exceptions", HomeAssistantError=HomeAssistantError)
    mod("homeassistant.helpers")
    mod("homeassistant.helpers.event", async_track_time_interval=lambda *a, **k: (lambda: None))
    mod("homeassistant.helpers.storage", Store=Store)
    mod("homeassistant.helpers.update_coordinator", DataUpdateCoordinator=DataUpdateCoordinator)
    mod("homeassistant.components")
    mod("homeassistant.components.bluetooth")
    mod("bleak")
    mod("bleak.backends")
    mod("bleak.backends.device", BLEDevice=object)
    mod("bleak.exc", BleakError=type("BleakError", (Exception,), {}))
    mod("bleak_retry_connector", BleakClientWithServiceCache=object, establish_connection=None)
    mod("tinytuya")
    pkg = types.ModuleType("inkbird_isc029bw")
    pkg.__path__ = [str(ROOT / "inkbird_isc029bw")]
    sys.modules["inkbird_isc029bw"] = pkg


_stub_homeassistant()
from inkbird_isc029bw import coordinator as co  # noqa: E402
from inkbird_isc029bw import frames  # noqa: E402


class FakeBle:
    def __init__(self):
        self.connected = True
        self.writes = []

    async def async_write(self, short, frame):
        self.writes.append((short, frame))


class FakeHass:
    def __init__(self):
        self.bus = types.SimpleNamespace(async_fire=lambda *a, **k: None)

    def async_create_task(self, coro):
        coro.close()


def make(model):
    entry = types.SimpleNamespace(
        data={"model": model, "ble_address": "AA:BB:CC:DD:EE:FF"}, unique_id="AA:BB", entry_id="e1"
    )
    c = co.InkbirdCoordinator.__new__(co.InkbirdCoordinator)
    co.DataUpdateCoordinator.__init__(c, FakeHass(), None)
    c.model = co.get_model(model)
    c.data = co.InkbirdState()
    c._wifi = None
    c._ble = FakeBle()
    c.analyzer = co.CookAnalyzer(co.MEAT_PROBES)
    c._cook_store = co.Store()
    c._cook_saved = 0.0
    c.targets_fn = lambda: [None] * co.MEAT_PROBES
    c.preset_fn = lambda: None
    return c


def test_027_frames_and_writes():
    c = make("isc027bw")
    c._ble_frame("fff2", struct.pack("<HHHHB", 2300, 1500, 6000, 1200, 40) + bytes(11))
    assert c.data.probes_f == [230.0, 150.0, None, 120.0, None] and c.data.fan_pct == 40
    assert round(c.data.probe_c(0)) == 110
    c._ble_frame("fff1", frames.encode_027_fan(bytes(20), False))
    c._ble_frame("fff3", frames.encode_027_targets(bytes(20), pit_target_c=107, alarms_c={0: 90}))
    assert c.data.fan_on is False and round(c.data.grill_target_c) == 107
    assert c.data.device_alarms_c[0] == 90.0
    asyncio.run(c.async_write_settings(fan_on=True))
    asyncio.run(c.async_write_settings(grill_target_f10=frames.c_to_f10(121)))
    asyncio.run(c.async_write_device_alarm(1, 95))
    shorts = [s for s, _ in c._ble.writes]
    assert shorts == ["fff1", "fff3", "fff3"]
    assert c.data.fan_on is True and round(c.data.grill_target_c) == 121
    assert c.data.device_alarms_c[:2] == [90.0, 95.0]


def test_007_frames_and_writes():
    c = make("isc007bw")
    c._ble_frame("fff6", struct.pack("<HHHB", 2300, 1500, 6000, 25) + bytes(13))
    assert c.data.probes_f[:3] == [230.0, 150.0, None] and c.data.probes_f[3:] == [None, None]
    c._ble_frame("fff1", bytes([0, 1, 0, 0, 0, 1, 10] + [0] * 13))
    c._ble_frame("fff3", frames.encode_007_targets(bytes(20), pit_target_c=110))
    asyncio.run(c.async_write_settings(fan_on=True, grill_target_f10=frames.c_to_f10(120)))
    assert [s for s, _ in c._ble.writes] == ["fff1", "fff3"]
    assert c.data.fan_on is True and round(c.data.grill_target_c) == 120


def test_writes_need_a_base_frame():
    c = make("isc027bw")
    try:
        asyncio.run(c.async_write_settings(fan_on=True))
    except co.HomeAssistantError as err:
        assert "No settings" in str(err)
    else:
        raise AssertionError("expected an error without a base frame")


def test_029_still_uses_its_frames():
    c = make("isc029bw")
    live = bytes.fromhex("af0270177017701770170000 00fc08010164640101001800 00bd82".replace(" ", ""))
    c._ble_frame("fff2", live)
    assert c.data.probe_battery == [100, 100] and c.data.probe_docked == [True, True]
    try:
        c.async_write_device_alarm  # exists
        asyncio.run(c.async_write_device_alarm(0, 70))
    except co.HomeAssistantError as err:
        assert "no probe alarms" in str(err)
