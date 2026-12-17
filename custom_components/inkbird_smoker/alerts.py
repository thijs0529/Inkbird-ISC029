"""Cook alerts and the iOS Live Activity, sent to the targets chosen during setup.

* Probe near done (target - offset)                    -> time-sensitive
* Probe done                                           -> critical, repeated:
  3 notifications 3 s apart, then a 30 s pause, until "Seen" is tapped, the
  Home Assistant app is opened, the "Stop alarm" button is pressed, the probe is
  pulled or alerts are switched off (max 30 minutes).
* Pit temperature off target for N minutes (only while the controller regulates,
  and not while the lid is open or the pit is recovering from it)
* Probe enters / leaves the stall
* Cook finished, with a short summary
* Controller offline for N minutes
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_SEEN_PREFIX,
    ALERT_KINDS,
    DEFAULT_NEAR_DONE_OFFSET,
    DEFAULT_OFFLINE_MINUTES,
    DEFAULT_PIT_DEVIATION,
    DEFAULT_PIT_DEVIATION_MINUTES,
    DOMAIN,
    EVENT_ALARM_STOPPED,
    EVENT_ALERT,
    EVENT_COOK_FINISHED,
    MEAT_PROBES,
    OPT_ALERT_KINDS,
    OPT_LIVE_ACTIVITY_TARGET,
    OPT_NEAR_DONE_OFFSET,
    OPT_NOTIFY_TARGETS,
    OPT_OFFLINE_MINUTES,
    OPT_PIT_DEVIATION,
    OPT_PIT_DEVIATION_MINUTES,
    OPT_REPEAT_DONE,
    PHONES_ONLY_KINDS,
    REPEAT_BURST,
    REPEAT_BURST_GAP,
    REPEAT_MAX_MINUTES,
    REPEAT_PAUSE,
)
from .messages import text

if TYPE_CHECKING:
    from . import InkbirdRuntime

_LOGGER = logging.getLogger(__name__)

LIVE_TAG = "inkbird_smoker_live"
LIVE_MIN_INTERVAL = 60  # s between Live Activity updates (they are silent, see _live_update)
ARM_WINDOW = 5  # pit must come within 5 °C of target before deviation alerts arm
HYSTERESIS = 2  # °C below a threshold before an alert can fire again


def _fmt(value: float | None) -> str:
    return "–" if value is None else f"{value:.1f}"


def _hhmm(ts: float | None) -> str:
    return dt_util.as_local(dt_util.utc_from_timestamp(ts)).strftime("%H:%M") if ts else "–"


def _duration(minutes: int) -> str:
    return f"{minutes // 60} h {minutes % 60:02d} min"


class AlertManager:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, runtime: InkbirdRuntime) -> None:
        self.hass = hass
        self.entry = entry
        self.runtime = runtime
        self._unsubs: list[Callable[[], None]] = []
        self._near_latched = [False] * MEAT_PROBES
        self._done_latched = [False] * MEAT_PROBES
        # the target an alert was given for: no new alerts until the target changes
        self._latched_for: list[float | None] = [None] * MEAT_PROBES
        self._cook_done = False
        self._stalled = [False] * MEAT_PROBES
        self._done_tasks: list[asyncio.Task | None] = [None] * MEAT_PROBES
        self._seen: dict[str, asyncio.Event] = {}
        self._pit_armed = False
        self._pit_bad_since: float | None = None
        self._pit_alerted = False
        self._offline_since: float | None = None
        self._offline_alerted = False
        self._live_text: str | None = None
        self._live_title: str | None = None
        # After a finished cook (or a tapped "done" alert) the Live Activity stays off until
        # something is set up again: regulation on, another preset, a new probe or pit target.
        self._live_done = False
        self.live_paused = False  # switched off by hand: no automatic start until switched on
        self._live_fp: tuple | None = None
        self._live_fan_on: bool | None = None
        self._live_sent_at = 0.0
        self._live_active = False

    # --- options ----------------------------------------------------------
    @property
    def _opts(self) -> dict[str, Any]:
        return self.entry.options

    @property
    def targets(self) -> list[str]:
        return list(self._opts.get(OPT_NOTIFY_TARGETS, []))

    def _t(self, key: str, **values: Any) -> str:
        return text(self.hass.config.language, key, **values)

    def kind_enabled(self, kind: str) -> bool:
        """Configure → Alert types (not set = every kind)."""
        return kind in self._opts.get(OPT_ALERT_KINDS, ALERT_KINDS)

    def targets_for(self, kind: str) -> tuple[list[str], bool]:
        """Targets for one kind of alert, and whether to skip non-phone targets."""
        if not self.kind_enabled(kind):
            return [], False
        return self.targets, kind in PHONES_ONLY_KINDS

    # --- lifecycle --------------------------------------------------------
    @callback
    def start(self) -> None:
        coord = self.runtime.coordinator
        self._unsubs.append(coord.async_add_listener(self._evaluate))
        self._unsubs.append(async_track_time_interval(self.hass, self._tick, _interval(10)))
        self._unsubs.append(
            self.hass.bus.async_listen("mobile_app_notification_action", self._on_action)
        )
        # Opening the HA app (e.g. by tapping the notification) also counts as seen
        self._unsubs.append(self.hass.bus.async_listen("ios.became_active", self._on_app_open))
        self._unsubs.append(self.hass.bus.async_listen(EVENT_COOK_FINISHED, self._on_cook_finished))

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self._silence()

    async def _regulation_off(self) -> None:
        try:
            await self.runtime.coordinator.async_write_settings(fan_on=False)
        except HomeAssistantError as err:
            _LOGGER.warning("Could not switch regulation off after the cook: %s", err)

    async def _mute_controller(self) -> None:
        """Clear the controller's own probe alarms that went off, so it stops beeping."""
        coordinator = self.runtime.coordinator
        if not getattr(getattr(coordinator, "model", None), "device_alarms", False):
            return
        for i in range(MEAT_PROBES):
            if self._done_latched[i] and coordinator.data.device_alarms_c[i] is not None:
                try:
                    await coordinator.async_write_device_alarm(i, None)
                except HomeAssistantError as err:
                    _LOGGER.debug("Could not mute the controller for probe %s: %s", i + 1, err)

    @callback
    def _silence(self) -> bool:
        """End every running done-alarm here; True if one was running."""
        running = bool(self._seen)
        for ev in self._seen.values():
            ev.set()
        return running

    @callback
    def stop_alarms(self, *, pressed: bool = False) -> None:
        """Acknowledge the done-alarm (Seen, app opened, Stop alarm button).

        Fires `inkbird_smoker_alarm_stopped`, so other devices that were alerted (a display,
        a speaker) can stop as well: always for the Stop alarm button, otherwise only when
        an alarm was actually running.
        """
        running = self._silence()
        if getattr(self, "runtime", None) is not None:
            self.hass.async_create_task(self._mute_controller())
        if running or pressed:
            self.hass.bus.async_fire(
                EVENT_ALARM_STOPPED,
                {"entry_id": self.entry.entry_id, "device_id": self._device_id()},
            )

    @callback
    def alerts_toggled(self, enabled: bool) -> None:
        if not enabled:
            self.stop_alarms(pressed=True)
            self.hass.async_create_task(self._live_clear())

    # --- events -----------------------------------------------------------
    @callback
    def _on_action(self, event: Event) -> None:
        if str(event.data.get("action")) in self._seen:
            self.stop_alarms()
            self._end_live_cook()

    @callback
    def _on_app_open(self, event: Event) -> None:
        # opening the app (e.g. tapping the notification) = seen; ends the Live Activity too
        if self._seen:
            self._end_live_cook()
        self.stop_alarms()

    @callback
    def _end_live_cook(self) -> None:
        self._live_done = True
        if self._live_active:
            self.hass.async_create_task(self._live_clear())

    @callback
    def _on_cook_finished(self, event: Event) -> None:
        if not self.runtime.alerts_enabled:
            return
        d = event.data
        parts = [_duration(int(d.get("duration_min") or 0))]
        if d.get("preset"):
            parts.append(str(d["preset"]))
        for n, p in (d.get("probes") or {}).items():
            line = f"P{n} max {_fmt(p.get('max'))} °C"
            if p.get("stall_min"):
                line += f" (stall {p['stall_min']} min)"
            parts.append(line)
        if d.get("lid_opened"):
            parts.append(self._t("cook_lid", count=d["lid_opened"]))
        self._fire(
            self._t("cook_title"),
            " · ".join(parts),
            critical=False,
            tag="inkbird_cook",
            kind="cook",
        )

    # --- evaluation -------------------------------------------------------
    @callback
    def _tick(self, _now: Any) -> None:
        self._evaluate()

    @callback
    def _evaluate(self) -> None:
        rt = self.runtime
        data = rt.coordinator.data
        if not rt.alerts_enabled:
            return
        opts = self._opts
        offset = float(opts.get(OPT_NEAR_DONE_OFFSET, DEFAULT_NEAR_DONE_OFFSET))

        for i in range(MEAT_PROBES):
            temp = data.probe_c(i + 1)
            target = rt.probe_targets[i]
            if temp is None or target is None or target != self._latched_for[i]:
                # probe out, no target or a new target: alerts may come again
                self._near_latched[i] = self._done_latched[i] = False
                self._latched_for[i] = target
            if temp is None or target is None:
                continue
            if not self._near_latched[i] and target - offset <= temp < target:
                self._near_latched[i] = True
                eta = rt.coordinator.analyzer.probes[i].eta
                self._fire(
                    self._t("near_title", n=i + 1),
                    self._t("near_msg", temp=_fmt(temp), target=f"{target:.0f}")
                    + (self._t("near_eta", eta=_hhmm(eta)) if eta else ""),
                    critical=False,
                    tag=f"inkbird_near_{i + 1}",
                    kind="near_done",
                )
            if not self._done_latched[i] and temp >= target:
                self._done_latched[i] = self._near_latched[i] = True
                task = self._done_tasks[i]
                if self.kind_enabled("done") and (task is None or task.done()):
                    self._done_tasks[i] = self.entry.async_create_background_task(
                        self.hass, self._done_alarm(i), f"inkbird_done_{i + 1}"
                    )

        # every probe with a target done: the cook is finished
        active = [
            i
            for i in range(MEAT_PROBES)
            if rt.probe_targets[i] is not None and data.probe_c(i + 1) is not None
        ]
        done = bool(active) and all(self._done_latched[i] for i in active)
        if done and not self._cook_done:
            self._cook_done = True
            if rt.stop_when_done and data.fan_on:
                self.hass.async_create_task(self._regulation_off())
        elif not done:
            self._cook_done = False

        # stall begin / end
        analyzer = rt.coordinator.analyzer
        for i in range(MEAT_PROBES):
            p = analyzer.probes[i]
            if p.stalled and not self._stalled[i]:
                self._fire(
                    self._t("stall_title", n=i + 1),
                    self._t("stall_msg", temp=_fmt(p.last_temp), since=_hhmm(p.stall_since)),
                    critical=False,
                    tag=f"inkbird_stall_{i + 1}",
                    kind="stall",
                )
            elif not p.stalled and self._stalled[i] and p.last_temp is not None:
                self._fire(
                    self._t("stall_end_title", n=i + 1),
                    self._t(
                        "stall_end_msg",
                        temp=_fmt(p.last_temp),
                        minutes=round(p.stall_total(time.time()) / 60),
                    ),
                    critical=False,
                    tag=f"inkbird_stall_{i + 1}",
                    kind="stall",
                )
            self._stalled[i] = p.stalled

        now = time.monotonic()
        # pit deviation, only while the controller regulates and the lid is closed
        pit, pit_target = data.probe_c(0), rt.coordinator.pit_target_c
        if analyzer.lid_open:
            self._pit_bad_since = None
        elif pit is None or pit_target is None or not data.fan_on:
            self._pit_armed = False
            self._pit_bad_since = None
            self._pit_alerted = False
        else:
            diff = abs(pit - pit_target)
            if diff <= ARM_WINDOW:
                self._pit_armed = True
            limit = float(opts.get(OPT_PIT_DEVIATION, DEFAULT_PIT_DEVIATION))
            if self._pit_armed and diff > limit:
                self._pit_bad_since = self._pit_bad_since or now
                minutes = float(opts.get(OPT_PIT_DEVIATION_MINUTES, DEFAULT_PIT_DEVIATION_MINUTES))
                if not self._pit_alerted and now - self._pit_bad_since >= minutes * 60:
                    self._pit_alerted = True
                    self._fire(
                        self._t("pit_title"),
                        self._t("pit_msg", temp=_fmt(pit), target=f"{pit_target:.0f}"),
                        critical=False,
                        tag="inkbird_pit",
                        kind="pit",
                    )
            elif diff <= limit:
                self._pit_bad_since = None
                self._pit_alerted = False

        # offline
        if data.available:
            self._offline_since = None
            self._offline_alerted = False
        else:
            self._offline_since = self._offline_since or now
            minutes = float(opts.get(OPT_OFFLINE_MINUTES, DEFAULT_OFFLINE_MINUTES))
            if not self._offline_alerted and now - self._offline_since >= minutes * 60:
                self._offline_alerted = True
                self._fire(
                    self._t("offline_title"),
                    self._t("offline_msg", minutes=f"{minutes:.0f}"),
                    critical=False,
                    tag="inkbird_offline",
                    kind="offline",
                )

        self._live_update()

    # --- done alarm -------------------------------------------------------
    async def _done_alarm(self, i: int) -> None:
        rt = self.runtime
        action = f"{ACTION_SEEN_PREFIX}{i + 1}_{int(time.time())}"
        seen = self._seen[action] = asyncio.Event()
        repeat = self._opts.get(OPT_REPEAT_DONE, True)
        start = time.monotonic()
        first = True

        def finished() -> bool:
            return (
                seen.is_set()
                or not rt.alerts_enabled
                or rt.coordinator.data.probe_c(i + 1) is None
                or time.monotonic() - start > REPEAT_MAX_MINUTES * 60
            )

        async def wait(seconds: float) -> bool:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(seen.wait(), seconds)
            return finished()

        try:
            while not finished():
                for _ in range(REPEAT_BURST):
                    temp = rt.coordinator.data.probe_c(i + 1)
                    target = rt.probe_targets[i]
                    await self._send(
                        self._t("done_title", n=i + 1),
                        self._t("done_msg", temp=_fmt(temp), target=f"{target:.0f}"),
                        critical=True,
                        tag=f"inkbird_done_{i + 1}",
                        action=action if repeat else None,
                        phones_only=not first,
                        announce=first,
                    )
                    first = False
                    if not repeat or await wait(REPEAT_BURST_GAP):
                        return
                if await wait(REPEAT_PAUSE):
                    return
        finally:
            self._seen.pop(action, None)

    def _device_id(self) -> str | None:
        """The HA device, so device triggers and blueprints can pick this controller."""
        coordinator = getattr(getattr(self, "runtime", None), "coordinator", None)
        if getattr(coordinator, "device_id", None) is None:
            return None
        devices = dr.async_get(self.hass)
        identifier = (DOMAIN, coordinator.device_id)
        if hasattr(devices, "async_get_device_by_identifier"):  # HA 2026.12+
            device = devices.async_get_device_by_identifier(identifier, self.entry.entry_id)
        else:
            device = devices.async_get_device(identifiers={identifier})
        return device.id if device else None

    # --- sending ----------------------------------------------------------
    @callback
    def _fire(self, title: str, message: str, **kwargs: Any) -> None:
        self.hass.async_create_task(self._send(title, message, **kwargs))

    async def _send(
        self,
        title: str,
        message: str,
        *,
        critical: bool,
        tag: str | None = None,
        action: str | None = None,
        kind: str = "done",
        phones_only: bool = False,
        announce: bool = True,
    ) -> None:
        if not self.kind_enabled(kind):
            return
        if announce:
            # for automations: forward to a display, speaker, lights, …
            probe = int(tag.rsplit("_", 1)[1]) if tag and tag[-1].isdigit() else None
            self.hass.bus.async_fire(
                EVENT_ALERT,
                {
                    "entry_id": self.entry.entry_id,
                    "device_id": self._device_id(),
                    "kind": kind,
                    "probe": probe,
                    "title": title,
                    "message": message,
                    "critical": critical,
                },
            )
        ent_reg = er.async_get(self.hass)
        targets, kind_phones_only = self.targets_for(kind)
        phones_only = phones_only or kind_phones_only
        for target in targets:
            try:
                if target.startswith("notify.mobile_app_"):
                    data: dict[str, Any] = {
                        # iOS
                        "push": (
                            {"sound": {"name": "default", "critical": 1, "volume": 1.0}}
                            if critical
                            else {"interruption-level": "time-sensitive"}
                        ),
                        # Android
                        "ttl": 0,
                        "priority": "high",
                    }
                    if critical:
                        data["channel"] = "alarm_stream"
                    if tag:
                        data["tag"] = tag
                    if action:
                        data["actions"] = [{"action": action, "title": self._t("seen")}]
                    await self.hass.services.async_call(
                        "notify",
                        target.split(".", 1)[1],
                        {"title": title, "message": message, "data": data},
                    )
                elif phones_only:
                    continue
                elif ent_reg.async_get(target) or self.hass.states.get(target):
                    await self.hass.services.async_call(
                        "notify",
                        "send_message",
                        {"entity_id": target, "title": title, "message": message},
                    )
                else:
                    await self.hass.services.async_call(
                        "notify",
                        target.split(".", 1)[1],
                        {"title": title, "message": message},
                    )
            except Exception:
                _LOGGER.warning("Could not send notification to %s", target, exc_info=True)

    # --- Live Activity (iOS) / Live Update (Android) ----------------------------
    def _live_target(self) -> str | None:
        return self._opts.get(OPT_LIVE_ACTIVITY_TARGET) or None

    @property
    def live_available(self) -> bool:
        return bool(self._live_target())

    @property
    def live_on(self) -> bool:
        return self._live_active

    @callback
    def set_live(self, on: bool) -> None:
        """The Live Activity switch: off pauses it until switched on again by hand."""
        self.live_paused = not on
        if on:
            self._live_done = False
            self._live_sent_at = float("-inf")
            self._live_update()
        elif self._live_active:
            self._live_text, self._live_active = None, False
            self.hass.async_create_task(self._send_live_clear())

    async def _send_live_clear(self) -> None:
        if target := self._live_target():
            await self.hass.services.async_call(
                "notify",
                target.split(".", 1)[1],
                {"message": "clear_notification", "data": {"tag": LIVE_TAG}},
            )

    @callback
    def _live_rearm(self) -> None:
        """Lift the 'cook finished' pause once something is set up again."""
        rt = self.runtime
        pit_target = rt.coordinator.pit_target_c
        fp = (
            tuple(rt.probe_targets),
            rt.preset,
            None if pit_target is None else round(pit_target),
        )
        fan_on = rt.coordinator.data.fan_on
        if self._live_done and (
            (self._live_fp is not None and fp != self._live_fp)
            or (fan_on and self._live_fan_on is False)
        ):
            self._live_done = False
        self._live_fp, self._live_fan_on = fp, fan_on

    @callback
    def _live_update(self) -> None:
        target = self._live_target()
        if not target or not self.runtime.alerts_enabled:
            return
        self._live_rearm()
        if self._live_done or self.live_paused:
            return
        data = self.runtime.coordinator.data
        rows = []
        for i in range(MEAT_PROBES):
            temp, goal = data.probe_c(i + 1), self.runtime.probe_targets[i]
            if temp is not None and goal:
                rows.append((i + 1, round(temp), round(goal)))
        if not rows:
            if self._live_active:
                self.hass.async_create_task(self._live_clear())
            return
        if all(temp >= goal for _, temp, goal in rows):
            # every probe reached its target: the cook is done, end the Live Activity
            self._end_live_cook()
            return
        pit = data.probe_c(0)
        lines = []
        for n, (probe, temp, goal) in enumerate(rows):
            line = f"P{probe}: {temp}° → {goal}°{' ✓' if temp >= goal else ''}"
            if n == 0 and pit is not None:
                line += f" · {self._t('pit')}: {round(pit)}°"
            lines.append(line)
        text = "\n".join(lines)
        # title: the chosen preset, else "BBQ". iOS can't change a Live Activity's title, so a
        # new preset ends the activity and starts a fresh one (that start may alert once).
        title = self.runtime.preset or "BBQ"
        restart = self._live_active and title != self._live_title
        if restart:
            self._live_text, self._live_active, self._live_sent_at = None, False, float("-inf")
        now = time.monotonic()
        if text == self._live_text or now - self._live_sent_at < LIVE_MIN_INTERVAL:
            return
        lead = max(rows, key=lambda r: r[1] / r[2])
        color = (
            "#43A047" if lead[1] >= lead[2] else "#FB8C00" if lead[1] >= lead[2] - 5 else "#E53935"
        )
        # Only the start may alert; every later update is silent (iOS: no sound/vibration, no
        # lighting up the screen; Android: alert_once). Alerts themselves still come through.
        first = not self._live_active
        self._live_text, self._live_sent_at, self._live_active = text, now, True
        self._live_title = title
        extra = {} if first else {"silent": True}
        service = target.split(".", 1)[1]
        start = self.hass.services.async_call(
            "notify",
            service,
            {
                "title": title,
                "message": text,
                "data": {
                    "tag": LIVE_TAG,
                    "live_update": True,
                    "progress": min(lead[1], lead[2]),
                    "progress_max": lead[2],
                    "critical_text": f"{lead[1]}°",
                    "notification_icon": "mdi:grill",
                    "notification_icon_color": color,
                    "progress_bar_color": color,
                    "color": color,
                    "alert_once": True,
                    **extra,
                },
            },
        )

        async def _send() -> None:
            if restart:  # end the old activity first, then start the new one
                await self.hass.services.async_call(
                    "notify", service, {"message": "clear_notification", "data": {"tag": LIVE_TAG}}
                )
            await start

        self.hass.async_create_task(_send())

    async def _live_clear(self) -> None:
        target = self._live_target()
        self._live_text, self._live_active = None, False
        if target:
            await self.hass.services.async_call(
                "notify",
                target.split(".", 1)[1],
                {"message": "clear_notification", "data": {"tag": LIVE_TAG}},
            )


def _interval(seconds: int):
    from datetime import timedelta

    return timedelta(seconds=seconds)
