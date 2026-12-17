"""Push-based coordinator: merges Bluetooth and Wi-Fi (Tuya LAN) data for every model."""

from __future__ import annotations

import base64
import contextlib
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import dps007, frames
from .analysis import CookAnalyzer
from .ble import InkbirdBle
from .const import (
    CONF_BLE_ADDRESS,
    CONF_DEVICE_ID,
    CONF_LOCAL_KEY,
    CONF_MODEL,
    CONF_PROTOCOL_VERSION,
    DEFAULT_PROTOCOL_VERSION,
    DOMAIN,
    DP_LIVE,
    DP_SETTINGS,
    DP_STATE,
    EVENT_COOK_FINISHED,
    FAN_AUTO,
    FAN_FIXED,
    FAN_OFF,
    GRILL_UNPLUGGED_BIT,
    MEAT_PROBES,
    PROBE_COUNT,
    SOURCE_BLUETOOTH,
    SOURCE_OFFLINE,
    SOURCE_WIFI,
)
from .models import FAMILY_FFF3, FAMILY_ISC007, FAMILY_TUYA_FRAMES, Model, get_model
from .overshoot import OvershootGuard
from .protocol import (
    LiveData,
    SettingsData,
    c_to_f10,
    decode_live,
    decode_live_bytes,
    decode_settings,
    decode_settings_bytes,
    encode_settings,
)
from .tuya import TuyaLink

_LOGGER = logging.getLogger(__name__)


@dataclass
class InkbirdState:
    wifi_connected: bool = False
    ble_connected: bool = False
    probes_f: list[float | None] = field(default_factory=lambda: [None] * PROBE_COUNT)
    grill_target_f: float | None = None
    fan_on: bool | None = None
    fan_pct: int | None = None
    probe_battery: list[int | None] = field(default_factory=lambda: [None, None])
    probe_docked: list[bool | None] = field(default_factory=lambda: [None, None])
    # probe alarms stored in the controller itself (ISC-027BW / ISC-007BW), °C per meat probe
    device_alarms_c: list[float | None] = field(default_factory=lambda: [None] * MEAT_PROBES)
    # last raw frames per characteristic (base for writes on ISC-027BW / ISC-007BW)
    ble_raw: dict[str, bytes] = field(default_factory=dict)
    settings_raw: bytes | None = None
    raw_dps: dict[str, Any] = field(default_factory=dict)
    # fixed fan speed setting (ISC-007BW over Wi-Fi), %
    fan_speed_setting: int | None = None
    raw_ble_live: bytes | None = None

    @property
    def available(self) -> bool:
        return self.wifi_connected or self.ble_connected

    @property
    def source(self) -> str:
        if self.ble_connected:
            return SOURCE_BLUETOOTH
        if self.wifi_connected:
            return SOURCE_WIFI
        return SOURCE_OFFLINE

    def probe_c(self, slot: int) -> float | None:
        f = self.probes_f[slot]
        return None if f is None else (f - 32) / 1.8

    @property
    def grill_target_c(self) -> float | None:
        f = self.grill_target_f
        return None if f is None else (f - 32) / 1.8


class InkbirdCoordinator(DataUpdateCoordinator[InkbirdState]):
    """Both links stay up when possible; every frame is a fresh snapshot.

    Bluetooth pushes on every change (sub-second), Wi-Fi every ~69 s.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry)
        self.model: Model = get_model(entry.data.get(CONF_MODEL))
        self.device_id: str = entry.unique_id or entry.data.get(CONF_DEVICE_ID) or entry.entry_id
        self.data = InkbirdState()
        self._store: Store[dict[str, str]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.settings")
        self._wifi: TuyaLink | None = None
        if self.model.wifi and entry.data.get(CONF_HOST) and entry.data.get(CONF_LOCAL_KEY):
            self._wifi = TuyaLink(
                device_id=entry.data[CONF_DEVICE_ID],
                host=entry.data[CONF_HOST],
                local_key=entry.data[CONF_LOCAL_KEY],
                version=entry.data.get(CONF_PROTOCOL_VERSION, DEFAULT_PROTOCOL_VERSION),
                on_dps=self._dps_from_thread,
                on_available=self._wifi_from_thread,
                dp_list=dps007.DP_LIST if self.model.family == FAMILY_ISC007 else None,
                on_auth_failure=lambda: hass.loop.call_soon_threadsafe(self._auth_failed),
            )
        # Time to done, stall, lid open and the cook log
        self.analyzer = CookAnalyzer(MEAT_PROBES)
        self._cook_store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.cooks")
        self._cook_saved = 0.0
        # experimental anti-overshoot (only models with anti_overshoot)
        self.guard = OvershootGuard()
        self._guard_store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}.overshoot"
        )
        self._guard_written: float | None = None
        self._guard_write_at = 0.0
        self._unsub_tick: Callable[[], None] | None = None
        # set by __init__.py: current probe targets (°C) and preset name
        self.targets_fn: Callable[[], list[float | None]] = lambda: [None] * MEAT_PROBES
        self.preset_fn: Callable[[], str | None] = lambda: None
        self._ble = InkbirdBle(
            hass,
            entry,
            self.model,
            entry.data.get(CONF_BLE_ADDRESS),
            on_frame=self._ble_frame,
            on_connected=self._ble_connected,
        )

    @property
    def has_wifi(self) -> bool:
        return self._wifi is not None

    @property
    def ble_address(self) -> str | None:
        return self._ble.address

    async def async_start(self) -> None:
        self.analyzer.load(await self._cook_store.async_load())
        self.guard.load(await self._guard_store.async_load())
        self._unsub_tick = async_track_time_interval(self.hass, self._tick, timedelta(minutes=1))
        stored = await self._store.async_load()
        if stored and stored.get("settings") and self.data.settings_raw is None:
            with contextlib.suppress(ValueError):
                self._apply_settings(decode_settings_bytes(bytes.fromhex(stored["settings"])))
        if self._wifi:
            self._wifi.start()
        self._ble.start()

    async def async_stop(self) -> None:
        if self._unsub_tick:
            self._unsub_tick()
            self._unsub_tick = None
        await self._cook_store.async_save(self.analyzer.as_dict())
        await self._guard_store.async_save(self.guard.as_dict())
        await self._ble.async_stop()
        if self._wifi:
            await self.hass.async_add_executor_job(self._wifi.stop)

    # --- shared ---------------------------------------------------------
    @callback
    def _apply_live(self, live: LiveData | None) -> None:
        if live is None:
            return
        self.data.probes_f = live.probes_f
        self.data.grill_target_f = live.grill_target_f  # unknown when the controller says so
        self.data.fan_on = live.fan_on
        self.data.fan_pct = live.fan_pct
        self.data.probe_battery = live.probe_battery
        self.data.probe_docked = live.probe_docked

    # --- analysis -------------------------------------------------------
    @callback
    def _analyze(self) -> None:
        d = self.data
        finished = self.analyzer.update(
            time.time(),
            d.probe_c(0),
            [d.probe_c(i) for i in range(1, PROBE_COUNT)],
            self.targets_fn(),
            self.pit_target_c,
            self.preset_fn(),
        )
        self._after_analysis(finished)
        self._run_guard()

    # --- anti-overshoot (experimental) -----------------------------------
    @property
    def guard_active(self) -> bool:
        return self.model.anti_overshoot and self.guard.enabled

    @property
    def pit_target_c(self) -> float | None:
        """The pit target the user asked for (not the stepped one the guard sends)."""
        if self.guard_active and self.guard.target is not None:
            return self.guard.target
        return self.data.grill_target_c

    @callback
    def _run_guard(self) -> None:
        if not self.model.anti_overshoot or not self.guard.enabled:
            return
        before = self.guard.offset
        action = self.guard.update(time.time(), self.data.probe_c(0), self.analyzer.lid_open)
        if self.guard.offset != before:
            self.hass.async_create_task(self._guard_store.async_save(self.guard.as_dict()))
        self.hass.async_create_task(self._apply_guard(action))

    async def _apply_guard(self, action: Any) -> None:
        now = time.time()
        try:
            if action.fan_on is not None:
                await self.async_write_settings(fan_on=action.fan_on)
            target = action.controller_target
            if (
                target is not None
                and (self._guard_written is None or abs(target - self._guard_written) >= 0.5)
                and now - self._guard_write_at >= 30
            ):
                self._guard_write_at = now
                await self.async_write_settings(grill_target_f10=c_to_f10(target))
                self._guard_written = target
        except HomeAssistantError as err:
            _LOGGER.debug("Anti-overshoot write skipped: %s", err)

    async def async_set_pit_target(self, celsius: float) -> None:
        """Pit target from the user (number, preset): via the guard when it is on."""
        if self.guard_active:
            self.guard.set_target(celsius)
            self._guard_written = None
            self._guard_write_at = 0.0
            self._run_guard()
            self.async_update_listeners()
            return
        await self.async_write_settings(grill_target_f10=c_to_f10(celsius))

    async def async_set_anti_overshoot(self, enabled: bool) -> None:
        if enabled and self.guard.target is None and self.data.grill_target_c is not None:
            self.guard.target = round(self.data.grill_target_c)
        action = self.guard.set_enabled(enabled)
        self._guard_written = None
        self._guard_write_at = 0.0
        await self._guard_store.async_save(self.guard.as_dict())
        if enabled:
            self._run_guard()
        else:
            await self._apply_guard(action)
        self.async_update_listeners()

    @callback
    def _tick(self, _now: Any = None) -> None:
        if self.analyzer.tick(time.time()):
            self._after_analysis(True)
            self.async_set_updated_data(self.data)
        self._run_guard()

    @callback
    def _after_analysis(self, finished: bool) -> None:
        if finished:
            self.hass.bus.async_fire(EVENT_COOK_FINISHED, self.analyzer.log[0])
            self.hass.async_create_task(self._cook_store.async_save(self.analyzer.as_dict()))
        elif self.analyzer.cook and time.time() - self._cook_saved > 300:
            # Bluetooth sends a frame every second: save at most every 5 minutes
            self._cook_saved = time.time()
            self.hass.async_create_task(self._cook_store.async_save(self.analyzer.as_dict()))

    @callback
    def _apply_settings(self, settings: SettingsData | None) -> None:
        if settings is None:
            return
        if settings.raw != self.data.settings_raw:
            self._store.async_delay_save(lambda: {"settings": settings.raw.hex()}, 5)
        self.data.settings_raw = settings.raw
        self.data.fan_on = settings.fan_on
        if settings.grill_target_f is not None:
            self.data.grill_target_f = settings.grill_target_f
        if self.model.device_alarms:
            self.data.device_alarms_c = [
                None if f is None else (f - 32) / 1.8 for f in settings.alarms_f
            ]

    # --- writing ----------------------------------------------------------
    async def async_write_settings(
        self, *, fan_on: bool | None = None, grill_target_f10: int | None = None
    ) -> None:
        """Change regulation (fan) and/or the pit target on the controller."""
        family = self.model.family
        if family == FAMILY_TUYA_FRAMES:
            await self._write_tuya_frames(fan_on=fan_on, grill_target_f10=grill_target_f10)
            return
        pit_c = None if grill_target_f10 is None else (grill_target_f10 / 10 - 32) / 1.8
        if family == FAMILY_FFF3:
            if fan_on is not None:
                await self._ble_write("fff1", frames.encode_027_fan(self._base("fff1"), fan_on))
            if pit_c is not None:
                await self._ble_write(
                    "fff3", frames.encode_027_targets(self._base("fff3"), pit_target_c=pit_c)
                )
        elif family == FAMILY_ISC007 and self._wifi_ready:
            self._send_007(dps007.encode(fan_on=fan_on, target_c=pit_c))
        elif family == FAMILY_ISC007:
            if fan_on is not None:
                await self._ble_write("fff1", frames.encode_007_fan(self._base("fff1"), fan_on))
            if pit_c is not None:
                await self._ble_write(
                    "fff3", frames.encode_007_targets(self._base("fff3"), pit_target_c=pit_c)
                )

    async def async_write_device_alarm(self, index: int, celsius: float | None) -> None:
        """Probe alarm stored in the controller itself (it beeps). index = meat probe 0-based."""
        if self.model.family == FAMILY_TUYA_FRAMES:
            await self._write_tuya_frames(
                alarms_f10={index: None if celsius is None else c_to_f10(celsius)}
            )
            return
        if self.model.family == FAMILY_FFF3:
            frame = frames.encode_027_targets(self._base("fff3"), alarms_c={index: celsius})
        elif self.model.family == FAMILY_ISC007 and self._wifi_ready:
            self._send_007(dps007.encode(alarm=(index, celsius)))
            return
        elif self.model.family == FAMILY_ISC007:
            frame = frames.encode_007_targets(self._base("fff3"), alarms_c={index: celsius})
        else:
            raise HomeAssistantError(f"The {self.model.name} has no probe alarms in the controller")
        await self._ble_write("fff3", frame)

    # --- fan mode: automatic regulation / fixed speed / off ----------------
    @property
    def has_fan_mode(self) -> bool:
        """Fixed fan speed available (ISC-007BW over Wi-Fi): fan mode select instead of a switch."""
        return self.model.fixed_fan and self.has_wifi

    @property
    def fan_mode(self) -> str | None:
        d = self.data
        if d.fan_on is None:
            return None
        if d.fan_on:
            return FAN_AUTO
        return FAN_FIXED if (d.fan_speed_setting or 0) > 0 else FAN_OFF

    async def async_set_fan_mode(self, mode: str, speed: int | None = None) -> None:
        """Automatic: the controller regulates. Fixed: regulation off, fan at a set speed. Untested."""
        if not self.model.fixed_fan:
            raise HomeAssistantError(f"The {self.model.name} has no fixed fan speed setting")
        if not self._wifi_ready:
            raise HomeAssistantError("The fan mode needs the Wi-Fi connection")
        if mode == FAN_AUTO:
            self._send_007(dps007.encode(fan_on=True))
        elif mode == FAN_FIXED:
            speed = speed or self.data.fan_speed_setting or 50
            self._send_007(dps007.encode(fan_on=False, fan_speed=speed))
        elif mode == FAN_OFF:
            self._send_007(dps007.encode(fan_on=False, fan_speed=0))
        else:
            raise HomeAssistantError(f"Unknown fan mode {mode}")

    async def async_write_fan_speed(self, percent: int) -> None:
        """Fixed fan speed: switches to fixed mode (no regulation) at this speed."""
        if percent <= 0:
            await self.async_set_fan_mode(FAN_OFF)
        else:
            await self.async_set_fan_mode(FAN_FIXED, percent)

    @property
    def can_write_settings(self) -> bool:
        """False while pit target / regulation cannot be changed yet (029/028: no settings)."""
        if self.model.family == FAMILY_TUYA_FRAMES:
            return self.data.settings_raw is not None
        return True

    @property
    def _wifi_ready(self) -> bool:
        return self._wifi is not None and self._wifi.available

    def _send_007(self, dps: dict[str, Any]) -> None:
        """ISC-007BW: write data points over Wi-Fi and show the result right away."""
        assert self._wifi is not None
        self._wifi.send_dps(dps)
        self._apply_007(dps)
        self.async_set_updated_data(self.data)

    def _apply_007(self, dps: dict[str, Any]) -> None:
        up = dps007.decode(dps)
        state = self.data
        for slot, c in up.temps_c.items():
            state.probes_f[slot] = None if c is None else c * 1.8 + 32
        if up.fan_pct is not None:
            state.fan_pct = up.fan_pct
        if up.fan_on is not None:
            state.fan_on = up.fan_on
        if up.target_c is not None:
            state.grill_target_f = up.target_c * 1.8 + 32
        if up.fan_speed_setting is not None:
            state.fan_speed_setting = up.fan_speed_setting
        for i, c in up.alarms_c.items():
            state.device_alarms_c[i] = c

    def _base(self, short: str) -> bytes:
        base = self.data.ble_raw.get(short)
        if base is None:
            raise HomeAssistantError(
                "No settings received from the controller yet, try again in a moment"
            )
        return base

    async def _ble_write(self, short: str, frame: bytes) -> None:
        if not self._ble.connected:
            raise HomeAssistantError(f"The {self.model.name} is not connected via Bluetooth")
        try:
            await self._ble.async_write(short, frame)
        except Exception as err:
            raise HomeAssistantError(f"Bluetooth write failed: {err}") from err
        self._ble_frame(short, frame)

    async def _write_tuya_frames(
        self,
        *,
        fan_on: bool | None = None,
        grill_target_f10: int | None = None,
        alarms_f10: dict[int, int | None] | None = None,
    ) -> None:
        """ISC-029BW / ISC-028BW: send the last settings frame back with fields changed."""
        base = self.data.settings_raw
        if base is None:
            # The ISC-029BW / 028BW only accept a complete settings frame, which they send
            # over Wi-Fi (DP 102) or Bluetooth (FFF5). Without it there is nothing to edit.
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="no_settings_wifi" if self._wifi_ready else "no_settings",
            )
        frame = encode_settings(
            base, fan_on=fan_on, grill_target_f10=grill_target_f10, alarms_f10=alarms_f10
        )
        if self._wifi and self._wifi.available:
            self._wifi.send_dps({DP_SETTINGS: base64.b64encode(frame).decode()})
        elif self._ble.connected:
            try:
                await self._ble.async_write("fff5", frame)
            except Exception as err:
                raise HomeAssistantError(f"Bluetooth write failed: {err}") from err
        else:
            raise HomeAssistantError("The controller is not connected")
        self._apply_settings(decode_settings_bytes(frame))
        self.async_set_updated_data(self.data)

    # --- Wi-Fi (worker thread) --------------------------------------------
    def _dps_from_thread(self, dps: dict[str, Any]) -> None:
        self.hass.loop.call_soon_threadsafe(self._apply_dps, dps)

    def _wifi_from_thread(self, available: bool) -> None:
        self.hass.loop.call_soon_threadsafe(self._apply_wifi, available)

    @callback
    def _apply_wifi(self, available: bool) -> None:
        self.data.wifi_connected = available
        self.async_set_updated_data(self.data)

    @callback
    def _apply_dps(self, dps: dict[str, Any]) -> None:
        state = self.data
        state.wifi_connected = True
        state.raw_dps.update(dps)
        if self.model.family == FAMILY_ISC007:
            self._apply_007(dps)
            if dps007.DP_PIT in dps or dps007.DP_P1 in dps or dps007.DP_P2 in dps:
                self._analyze()
            self.async_set_updated_data(state)
            return
        if DP_LIVE in dps:
            self._apply_live(decode_live(str(dps[DP_LIVE])))
        if isinstance(dps.get(DP_STATE), int) and dps[DP_STATE] & GRILL_UNPLUGGED_BIT:
            state.probes_f[0] = None
        if DP_SETTINGS in dps:
            self._apply_settings(decode_settings(str(dps[DP_SETTINGS])))
        if DP_LIVE in dps or DP_STATE in dps:
            self._analyze()
        self.async_set_updated_data(state)

    @callback
    def _auth_failed(self) -> None:
        """The local key no longer works (re-paired in the app): ask the user to log in again."""
        _LOGGER.warning("The Inkbird rejects the local key; starting re-authentication")
        self.config_entry.async_start_reauth(self.hass)

    # --- Bluetooth (event loop) -------------------------------------------
    @callback
    def _ble_connected(self, connected: bool) -> None:
        self.data.ble_connected = connected
        if connected:
            self._remember_ble_address()
        self.async_set_updated_data(self.data)

    @callback
    def _remember_ble_address(self) -> None:
        """Found by name (e.g. after a replacement): keep its address, so Bluetooth discovery
        doesn't offer this controller as a new device."""
        entry = self.config_entry
        address = self._ble.address
        if not address or entry.data.get(CONF_BLE_ADDRESS):
            return
        runtime = getattr(entry, "runtime_data", None)
        if runtime is not None:
            runtime.skip_reload = True  # only data changes, no need to restart
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_BLE_ADDRESS: address}
        )

    @callback
    def _ble_frame(self, short: str, frame: bytes) -> None:
        family = self.model.family
        state = self.data
        if family == FAMILY_TUYA_FRAMES:
            if short == "fff2":
                live = decode_live_bytes(frame)
                if live is None:
                    return
                state.raw_ble_live = frame
                self._apply_live(live)
                self._analyze()
            elif short == "fff5":
                self._apply_settings(decode_settings_bytes(frame))
            self.async_set_updated_data(state)
            return

        temps = targets = None
        if family == FAMILY_FFF3:
            if short == "fff2":
                temps = frames.decode_027_temps(frame)
            elif short == "fff1" and (fan := frames.decode_027_fan(frame)) is not None:
                state.ble_raw["fff1"] = frame[:20]
                state.fan_on = fan
            elif short == "fff3":
                targets = frames.decode_027_targets(frame)
                if targets:
                    state.ble_raw["fff3"] = frame[:20]
        elif family == FAMILY_ISC007:
            if short == "fff6":
                temps = frames.decode_007_temps(frame)
            elif short == "fff1" and (fan := frames.decode_007_fan(frame)) is not None:
                state.ble_raw["fff1"] = frame[:20]
                state.fan_on = fan
            elif short == "fff3":
                targets = frames.decode_007_targets(frame)
                if targets:
                    state.ble_raw["fff3"] = frame[:20]
        if temps is not None:
            state.raw_ble_live = frame
            probes = (temps.probes_f + [None] * PROBE_COUNT)[:PROBE_COUNT]
            state.probes_f = probes
            state.fan_pct = temps.fan_pct
            self._analyze()
        if targets is not None:
            if targets.pit_target_c is not None:
                state.grill_target_f = targets.pit_target_c * 1.8 + 32
            state.device_alarms_c = (targets.alarms_c + [None] * MEAT_PROBES)[:MEAT_PROBES]
        self.async_set_updated_data(state)
