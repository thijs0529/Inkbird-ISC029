"""Coordinator frame handling and writes per model, with a minimal stand-in for Home Assistant.

Home Assistant itself is not needed: the few pieces the coordinator imports are
replaced by tiny stubs, so the per-model logic can be tested anywhere.
"""

import asyncio
import contextlib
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
        def __init__(self, *args, translation_domain=None, translation_key=None, **kw):
            super().__init__(*args or (translation_key,))
            self.translation_key = translation_key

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
    mod("homeassistant.helpers.event", async_track_time_interval=lambda *a, **k: lambda: None)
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
    pkg = types.ModuleType("inkbird_smoker")
    pkg.__path__ = [str(ROOT / "inkbird_smoker")]
    sys.modules["inkbird_smoker"] = pkg


_stub_homeassistant()
from inkbird_smoker import coordinator as co  # noqa: E402
from inkbird_smoker import frames  # noqa: E402


class FakeBle:
    def __init__(self):
        self.connected = True
        self.writes = []

    async def async_write(self, short, frame):
        self.writes.append((short, frame))


class FakeHass:
    def __init__(self):
        self.bus = types.SimpleNamespace(async_fire=lambda *a, **k: None)
        self.tasks = []

    def async_create_task(self, coro):
        self.tasks.append(coro)

    def run_tasks(self):
        while self.tasks:
            asyncio.run(self.tasks.pop(0))


def make(model):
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
    c.guard = co.OvershootGuard()
    c._guard_store = co.Store()
    c._guard_written = None
    c._guard_write_at = 0.0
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
    live = bytes.fromhex(
        "af0270177017701770170000 00fc08010164640101001800 00bd82".replace(" ", "")
    )
    c._ble_frame("fff2", live)
    assert c.data.probe_battery == [100, 100] and c.data.probe_docked == [True, True]
    # probe target in the controller: stored in the settings frame (needs one first)
    try:
        asyncio.run(c.async_write_device_alarm(0, 70))
        raise AssertionError("should need a settings frame")
    except co.HomeAssistantError as err:
        assert "no_settings" in str(err)


def test_027_anti_overshoot_steers_pit_target(monkeypatch):
    c = make("isc027bw")
    c._ble_frame("fff1", frames.encode_027_fan(bytes(20), True))
    c._ble_frame("fff3", frames.encode_027_targets(bytes(20), pit_target_c=110))
    c._ble_frame(
        "fff2", struct.pack("<HHHHB", 1220, 6000, 6000, 6000, 100) + bytes(11)
    )  # pit 50 °C
    c.hass.run_tasks()
    clock = [1000.0]
    monkeypatch.setattr(co.time, "time", lambda: clock[0])
    asyncio.run(c.async_set_anti_overshoot(True))
    c.hass.run_tasks()
    # approach: the controller gets 110 - 12 = 98 °C, the number still shows 110
    assert c.guard.phase == "approach" and round(c.data.grill_target_c) == 98
    assert c.pit_target_c == 110
    # pit far above target -> brake: regulation off
    clock[0] += 60
    pit_f10 = round((120 * 1.8 + 32) * 10)
    c._ble_frame("fff2", struct.pack("<HHHHB", pit_f10, 6000, 6000, 6000, 0) + bytes(11))
    c.hass.run_tasks()
    assert c.guard.phase == "brake" and c.data.fan_on is False
    # switching it off restores the real target
    clock[0] += 60
    asyncio.run(c.async_set_anti_overshoot(False))
    assert round(c.data.grill_target_c) == 110 and c.data.fan_on is True


def _alerts_module():
    sys.modules["homeassistant.core"].Event = object
    sys.modules.setdefault(
        "homeassistant.helpers.entity_registry",
        types.ModuleType("homeassistant.helpers.entity_registry"),
    )
    sys.modules["homeassistant.helpers"].entity_registry = sys.modules[
        "homeassistant.helpers.entity_registry"
    ]
    dr = sys.modules.setdefault(
        "homeassistant.helpers.device_registry",
        types.ModuleType("homeassistant.helpers.device_registry"),
    )
    dr.async_get = lambda hass: types.SimpleNamespace(
        async_get_device_by_identifier=lambda identifier, entry_id: types.SimpleNamespace(id="dev1")
    )
    sys.modules["homeassistant.helpers"].device_registry = dr
    util = sys.modules.setdefault("homeassistant.util", types.ModuleType("homeassistant.util"))
    util.dt = sys.modules.setdefault(
        "homeassistant.util.dt", types.ModuleType("homeassistant.util.dt")
    )
    from inkbird_smoker import alerts

    return alerts


def test_alert_types_are_separate_from_targets():
    alerts = _alerts_module()
    m = alerts.AlertManager.__new__(alerts.AlertManager)
    phone, tv = "notify.mobile_app_iphone", "notify.living_room_tv"
    m.entry = types.SimpleNamespace(options={"notify_targets": [phone, tv]})
    # not configured: every kind, stall/cook to phones only
    assert m.targets_for("done") == ([phone, tv], False)
    assert m.targets_for("stall") == ([phone, tv], True)
    # only "done" and "pit" ticked
    m.entry.options = {"notify_targets": [phone, tv], "alert_kinds": ["done", "pit"]}
    assert m.targets_for("done")[0] == [phone, tv]
    assert m.targets_for("pit")[0] == [phone, tv]
    assert m.targets_for("near_done")[0] == [] and not m.kind_enabled("stall")
    # nothing ticked: no alerts at all
    m.entry.options = {"notify_targets": [phone], "alert_kinds": []}
    assert all(m.targets_for(k)[0] == [] for k in alerts.ALERT_KINDS)


def _manager(language="nl", options=None):
    alerts = _alerts_module()
    m = alerts.AlertManager.__new__(alerts.AlertManager)
    events, calls = [], []

    class Services:
        async def async_call(self, domain, service, data):
            calls.append((domain, service, data))

    m.hass = types.SimpleNamespace(
        config=types.SimpleNamespace(language=language),
        bus=types.SimpleNamespace(async_fire=lambda ev, data: events.append((ev, data))),
        services=Services(),
        states=types.SimpleNamespace(get=lambda e: None),
    )
    sys.modules["homeassistant.helpers.entity_registry"].async_get = lambda hass: (
        types.SimpleNamespace(async_get=lambda e: None)
    )
    m.entry = types.SimpleNamespace(
        entry_id="e1", options=options or {"notify_targets": ["notify.mobile_app_iphone"]}
    )
    return alerts, m, events, calls


def test_done_alarm_send_and_alert_event():
    _alerts, m, events, calls = _manager()
    # the repeating done alarm passes phones_only/announce (crashed in 3.2.0)
    asyncio.run(
        m._send(
            m._t("done_title", n=2),
            "x",
            critical=True,
            tag="inkbird_done_2",
            phones_only=True,
            announce=True,
        )
    )
    assert calls and calls[0][2]["title"] == "🔥 Probe 2 is klaar!"
    assert events[0][0] == "inkbird_smoker_alert"
    assert (
        events[0][1]["kind"] == "done" and events[0][1]["probe"] == 2 and events[0][1]["critical"]
    )
    # repeats don't fire the event again
    asyncio.run(m._send("t", "x", critical=True, tag="inkbird_done_2", announce=False))
    assert len(events) == 1


def test_alert_language_and_disabled_kinds():
    _, m, events, calls = _manager(language="en")
    assert m._t("pit_title") == "⚠️ Pit temperature off target"
    _, m, events, calls = _manager(
        language="nl-NL",
        options={"notify_targets": ["notify.mobile_app_x"], "alert_kinds": ["done"]},
    )
    assert m._t("pit_title") == "⚠️ Grilltemperatuur wijkt af"
    asyncio.run(m._send("t", "x", critical=False, tag="inkbird_pit", kind="pit"))
    assert events == [] and calls == []  # disabled kind: no notification, no event


class FakeWifi:
    available = True

    def __init__(self):
        self.sent = []

    def send_dps(self, dps):
        self.sent.append(dps)


def test_007_over_wifi_reads_and_writes():
    c = make("isc007bw")
    c._wifi = FakeWifi()
    # values from the tuya-local profile: °C x 100, target in °C
    c._apply_dps(
        {
            "101": 10750,
            "102": 6420,
            "103": -10000,
            "105": 35,
            "106": 1,
            "112": 110,
            "111": 40,
            "114": 70,
            "115": 0,
        }
    )
    d = c.data
    assert (
        round(d.probe_c(0), 1) == 107.5 and round(d.probe_c(1), 1) == 64.2 and d.probe_c(2) is None
    )
    assert d.fan_pct == 35 and d.fan_on is True and round(d.grill_target_c) == 110
    assert d.device_alarms_c[:2] == [70.0, None] and d.fan_speed_setting == 40
    asyncio.run(c.async_write_settings(fan_on=False))
    asyncio.run(c.async_set_pit_target(121))
    asyncio.run(c.async_write_device_alarm(1, 95))
    asyncio.run(c.async_write_fan_speed(60))
    assert c._wifi.sent == [{"106": 0}, {"112": 121}, {"115": 95}, {"106": 0, "111": 60}]
    assert d.fan_on is False and round(d.grill_target_c) == 121 and d.fan_speed_setting == 60
    assert c.fan_mode == "fixed"
    assert c._ble.writes == []  # Wi-Fi preferred, no Bluetooth writes


def test_007_falls_back_to_bluetooth_without_wifi():
    c = make("isc007bw")
    c._wifi = None
    c._ble_frame("fff1", bytes([0, 1, 0, 0, 0, 1, 10] + [0] * 13))
    asyncio.run(c.async_write_settings(fan_on=True))
    assert [s for s, _ in c._ble.writes] == ["fff1"]
    try:
        asyncio.run(c.async_write_fan_speed(50))
    except co.HomeAssistantError as err:
        assert "Wi-Fi" in str(err)
    else:
        raise AssertionError("fixed fan speed needs Wi-Fi")


def test_007_fan_mode_is_clear():
    c = make("isc007bw")
    c._wifi = FakeWifi()
    assert c.has_fan_mode
    c._apply_dps({"106": 1, "111": 30})
    assert c.fan_mode == "automatic"  # regulating, even though a speed is stored
    asyncio.run(c.async_set_fan_mode("fixed"))
    assert c._wifi.sent[-1] == {"106": 0, "111": 30} and c.fan_mode == "fixed"
    asyncio.run(c.async_set_fan_mode("off"))
    assert c._wifi.sent[-1] == {"106": 0, "111": 0} and c.fan_mode == "off"
    asyncio.run(c.async_set_fan_mode("automatic"))
    assert c._wifi.sent[-1] == {"106": 1} and c.fan_mode == "automatic"
    # other models keep the plain "Automatic regulation" switch
    assert not make("isc029bw").has_fan_mode and not make("isc027bw").has_fan_mode


def test_diagnostics_hide_secrets():
    diag_mod = types.ModuleType("homeassistant.components.diagnostics")

    def async_redact_data(data, keys):
        return {k: ("**REDACTED**" if k in keys else v) for k, v in data.items()}

    diag_mod.async_redact_data = async_redact_data
    sys.modules["homeassistant.components.diagnostics"] = diag_mod
    from inkbird_smoker import diagnostics

    c = make("isc007bw")
    c._wifi = FakeWifi()
    c._apply_dps({"101": 10750, "106": 1})
    secret = "0123456789abcdef"
    entry = types.SimpleNamespace(
        version=1,
        minor_version=2,
        data={
            "model": "isc007bw",
            "local_key": secret,
            "host": "192.168.2.26",
            "device_id": "bfxyz",
        },
        options={"notify_targets": ["notify.mobile_app_x"], "near_done_offset": 5},
        runtime_data=types.SimpleNamespace(coordinator=c, probe_targets=[None] * 4, preset=None),
    )
    out = asyncio.run(diagnostics.async_get_config_entry_diagnostics(None, entry))
    text = repr(out)
    assert secret not in text and "192.168.2.26" not in text and "bfxyz" not in text
    assert "mobile_app_x" not in text
    assert out["model"]["key"] == "isc007bw" and out["raw"]["wifi_dps"]["101"] == 10750
    assert (
        round(out["state"]["probes_c"][0], 1) == 107.5 and out["state"]["fan_mode"] == "automatic"
    )


def test_029_without_settings_explains_and_greys_out():
    c = make("isc029bw")
    assert c.can_write_settings is False  # switch / pit target shown unavailable

    class Wifi:
        available = True

    for wifi, key in ((None, "no_settings"), (Wifi(), "no_settings_wifi")):
        c._wifi = wifi
        try:
            asyncio.run(c.async_write_settings(fan_on=True))
            raise AssertionError("should fail")
        except co.HomeAssistantError as err:
            assert err.translation_key == key
    assert make("isc027bw").can_write_settings is True


def _live_manager():
    _alerts, m, _events, calls = _manager(
        options={"live_activity_target": "notify.mobile_app_iphone"}
    )
    temps = {1: 60.0}
    data = types.SimpleNamespace(
        probe_c=lambda i: temps.get(i, 110.0 if i == 0 else None), fan_on=True
    )
    m.runtime = types.SimpleNamespace(
        alerts_enabled=True,
        preset=None,
        probe_targets=[90.0, None, None, None],
        coordinator=types.SimpleNamespace(data=data, pit_target_c=110.0),
    )
    m._live_text, m._live_sent_at, m._live_active, m._live_title = None, -1e9, False, None
    m._live_done, m._live_fp, m._live_fan_on, m._seen = False, None, None, {}
    m.live_paused = False
    tasks = []
    m.hass.async_create_task = lambda coro: tasks.append(coro)

    def update():
        m._live_sent_at = -1e9
        m._live_update()
        while tasks:
            asyncio.run(tasks.pop(0))

    return m, temps, data, calls, update


def test_live_activity_updates_are_silent():
    m, temps, _data, calls, update = _live_manager()
    update()  # start: may alert
    temps[1] = 65.0
    update()  # update: silent
    first, second = calls[0][2]["data"], calls[1][2]["data"]
    assert "silent" not in first and second["silent"] is True and second["alert_once"]
    assert calls[0][2]["title"] == "BBQ"
    # choosing a preset: the title can't change on iOS, so end + start a new activity
    m.runtime.preset = "Brisket"
    update()
    assert calls[2][2]["message"] == "clear_notification"
    assert calls[3][2]["title"] == "Brisket" and "silent" not in calls[3][2]["data"]


def test_live_activity_ends_when_done_until_set_up_again():
    m, temps, data, calls, update = _live_manager()
    update()
    temps[1] = 91.0  # target reached: cook done
    update()
    assert calls[-1][2]["message"] == "clear_notification" and m._live_done
    n = len(calls)
    temps[1] = 92.0
    update()
    assert len(calls) == n  # stays off
    data.fan_on = False
    update()
    data.fan_on = True  # regulation switched on again: new cook
    temps[1] = 20.0
    update()
    assert not m._live_done and calls[-1][2]["data"]["live_update"]
    # tapping the done alert (opening the app) also ends it
    m._seen = {"x": asyncio.Event()}
    m._on_app_open(None)
    assert m._live_done
    update()  # sends the clear; nothing new after that
    assert calls[-1][2]["message"] == "clear_notification"
    n = len(calls)
    update()
    assert len(calls) == n
    m.runtime.probe_targets[0] = 70.0  # new probe target re-arms
    update()
    assert not m._live_done


def test_live_activity_switch_off_pauses_until_switched_on():
    m, temps, _data, calls, update = _live_manager()
    update()
    assert m.live_on
    m.set_live(False)  # switched off by hand
    update()
    assert not m.live_on and calls[-1][2]["message"] == "clear_notification"
    n = len(calls)
    m.runtime.preset = "Brisket"  # a new cook would normally start it again...
    temps[1] = 50.0
    update()
    assert len(calls) == n and not m.live_on  # ...but not while paused
    m.set_live(True)
    update()
    assert m.live_on and calls[-1][2]["title"] == "Brisket"


def test_stop_alarm_tells_other_devices():
    m, _temps, _data, _calls, _update = _live_manager()
    fired = []
    m.hass.bus = types.SimpleNamespace(async_fire=lambda ev, data: fired.append(ev))
    m._on_app_open(None)  # nothing running: opening the app says nothing
    assert fired == []
    m.stop_alarms(pressed=True)  # the Stop alarm button always does
    assert fired == ["inkbird_smoker_alarm_stopped"]
    m._seen = {"a": asyncio.Event()}
    m._on_app_open(None)  # a running alarm acknowledged by opening the app
    assert fired.count("inkbird_smoker_alarm_stopped") == 2


def test_done_alert_once_per_target_and_regulation_off():
    _alerts, m, _events, _calls = _manager()
    temps = {1: 60.0}
    writes = []

    async def write_settings(**kw):
        writes.append(kw)

    data = types.SimpleNamespace(probe_c=lambda i: temps.get(i), fan_on=True)
    m.runtime = types.SimpleNamespace(
        alerts_enabled=True,
        stop_when_done=True,
        preset=None,
        probe_targets=[70.0, None, None, None],
        coordinator=types.SimpleNamespace(
            data=data,
            analyzer=types.SimpleNamespace(
                probes=[types.SimpleNamespace(eta=None, stalled=False)] * 4
            ),
            async_write_settings=write_settings,
        ),
    )
    m._near_latched, m._done_latched = [False] * 4, [False] * 4
    m._latched_for, m._cook_done = [None] * 4, False
    m._stalled = [False] * 4
    m._done_tasks = [None] * 4
    started = []
    m.entry.async_create_background_task = lambda hass, coro, name: (
        started.append(name),
        coro.close(),
    )[0]
    tasks = []
    m.hass.async_create_task = lambda coro: tasks.append(coro)

    def run():
        # later checks (pit, offline) need more stubs; the done / cook logic runs first
        with contextlib.suppress(AttributeError):
            m._evaluate()
        while tasks:
            asyncio.run(tasks.pop(0))

    temps[1] = 71.0
    run()
    assert started == ["inkbird_done_1"] and writes == [{"fan_on": False}]
    temps[1] = 65.0  # cools below the target ...
    run()
    temps[1] = 71.0  # ... and above again: no second alarm for the same target
    run()
    assert started == ["inkbird_done_1"]
    m.runtime.probe_targets[0] = 72.0  # a new target: may alert again
    temps[1] = 73.0
    run()
    assert started == ["inkbird_done_1", "inkbird_done_1"]
