"""Anti-overshoot (experimental): let Home Assistant steer the pit target.

Some controllers (notably the ISC-027BW) blow at full speed until the pit
target is reached and only then back off, so a kamado shoots well past the
target. This guard does what pitmasters do by hand:

* approach – the controller gets a lower target (the user's target minus a
  learned offset), so it backs off early;
* ramp     – once the pit gets there and is no longer rising fast, the
  target is raised in small steps;
* hold     – the controller has the real target;
* brake    – the pit is far above target anyway: regulation is switched off
  until the pit is close to the target again.

After each cook the overshoot seen in *hold* adjusts the offset for next time.
Pure logic without Home Assistant imports, so it can be tested on its own.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

PHASE_OFF = "off"
PHASE_APPROACH = "approach"
PHASE_RAMP = "ramp"
PHASE_HOLD = "hold"
PHASE_BRAKE = "brake"
PHASES = [PHASE_OFF, PHASE_APPROACH, PHASE_RAMP, PHASE_HOLD, PHASE_BRAKE]

DEFAULT_OFFSET = 12.0  # °C below the target while approaching
MIN_OFFSET = 4.0
MAX_OFFSET = 30.0
STEP = 3.0  # °C per ramp step
STEP_INTERVAL = 120.0  # s between ramp steps
MAX_RISE = 1.0  # °C/min: only step up when the pit rises slower than this
BRAKE_MARGIN = 8.0  # °C above target: switch regulation off
RELEASE_MARGIN = 2.0  # °C above target: switch regulation back on
ACCEPTED_OVERSHOOT = 3.0  # °C overshoot that needs no correction
LEARN_AFTER = 45 * 60.0  # s in hold before the overshoot is learned
LEARN_RATE = 0.5
RESTART_BELOW = 15.0  # °C below the approach target: start over (new fire, lid off long)


@dataclass
class GuardAction:
    """What the coordinator should write; None = leave as is."""

    controller_target: float | None = None
    fan_on: bool | None = None


@dataclass
class OvershootGuard:
    enabled: bool = False
    offset: float = DEFAULT_OFFSET
    target: float | None = None  # what the user wants
    phase: str = PHASE_OFF
    controller_target: float | None = None  # what the controller gets
    peak: float = 0.0  # max °C above target in hold / brake
    last_overshoot: float | None = None
    braked: bool = False
    _last_step: float = 0.0
    _hold_since: float | None = None
    _learned: bool = False
    _history: deque = field(default_factory=lambda: deque(maxlen=120))

    # --- control from the user -------------------------------------------
    def set_enabled(self, enabled: bool) -> GuardAction:
        self.enabled = enabled
        if not enabled:
            self._learn_if_due(force=True)
            self.phase = PHASE_OFF
            action = GuardAction(controller_target=self.target)
            if self.braked:
                action.fan_on = True
                self.braked = False
            return action
        self._restart()
        return GuardAction()

    def set_target(self, target: float) -> None:
        if self.target is not None and abs(target - self.target) < 0.5:
            return
        self._learn_if_due(force=True)
        self.target = target
        self._restart()

    def _restart(self) -> None:
        self.phase = PHASE_APPROACH if self.enabled and self.target is not None else PHASE_OFF
        self.peak = 0.0
        self._hold_since = None
        self._learned = False
        self._last_step = 0.0

    # --- every new pit reading ---------------------------------------------
    def rise_per_min(self, now: float) -> float | None:
        pts = [(t, v) for t, v in self._history if now - t <= 300]
        if len(pts) < 2 or pts[-1][0] - pts[0][0] < 60:
            return None
        return (pts[-1][1] - pts[0][1]) / (pts[-1][0] - pts[0][0]) * 60

    def update(self, now: float, pit: float | None, lid_open: bool = False) -> GuardAction:
        if pit is not None:
            self._history.append((now, pit))
        if not self.enabled or self.target is None or pit is None:
            return GuardAction()
        if lid_open:
            return GuardAction()  # the dip is not the fire; change nothing
        t = self.target
        action = GuardAction()

        if self.phase in (PHASE_HOLD, PHASE_BRAKE):
            self.peak = max(self.peak, pit - t)

        # brake: far above target, whatever the phase
        if pit >= t + BRAKE_MARGIN and self.phase != PHASE_BRAKE:
            self.phase = PHASE_BRAKE
            self.braked = True
            self.peak = max(self.peak, pit - t)
            action.fan_on = False
        elif self.phase == PHASE_BRAKE:
            if pit <= t + RELEASE_MARGIN:
                self.phase = PHASE_HOLD
                self._hold_since = self._hold_since or now
                if self.braked:
                    action.fan_on = True
                    self.braked = False
        elif self.phase == PHASE_APPROACH:
            approach = t - self.offset
            if pit >= t - 2:  # already there (e.g. switched on mid-cook)
                self.phase = PHASE_HOLD
                self._hold_since = now
            elif pit >= approach - 2:
                self.phase = PHASE_RAMP
                self._last_step = now
                self.controller_target = approach
        elif self.phase == PHASE_RAMP:
            if pit < t - self.offset - RESTART_BELOW:
                self._restart()
            elif now - self._last_step >= STEP_INTERVAL:
                rise = self.rise_per_min(now)
                if rise is not None and rise <= MAX_RISE:
                    base = (
                        self.controller_target
                        if self.controller_target is not None
                        else t - self.offset
                    )
                    self.controller_target = min(t, base + STEP)
                    self._last_step = now
                    if self.controller_target >= t:
                        self.phase = PHASE_HOLD
                        self._hold_since = now
        elif self.phase == PHASE_HOLD:
            if pit < t - self.offset - RESTART_BELOW:
                self._learn_if_due(force=True)
                self._restart()
            else:
                self._learn_if_due(now=now)

        action.controller_target = self.controller_target = self._wanted_target()
        return action

    def _wanted_target(self) -> float | None:
        t = self.target
        if t is None or not self.enabled:
            return t
        if self.phase == PHASE_APPROACH:
            return t - self.offset
        if self.phase == PHASE_RAMP:
            return self.controller_target if self.controller_target is not None else t - self.offset
        return t

    # --- learning -----------------------------------------------------------
    def _learn_if_due(self, now: float | None = None, force: bool = False) -> None:
        if self._learned or self._hold_since is None:
            return
        if not force and (now is None or now - self._hold_since < LEARN_AFTER):
            return
        self._learned = True
        self.last_overshoot = round(self.peak, 1)
        correction = LEARN_RATE * (self.peak - ACCEPTED_OVERSHOOT)
        self.offset = round(min(MAX_OFFSET, max(MIN_OFFSET, self.offset + correction)), 1)

    # --- persistence --------------------------------------------------------
    def as_dict(self) -> dict[str, Any]:
        return {"offset": self.offset, "last_overshoot": self.last_overshoot}

    def load(self, data: dict[str, Any] | None) -> None:
        if not data:
            return
        self.offset = float(data.get("offset", DEFAULT_OFFSET))
        self.last_overshoot = data.get("last_overshoot")

    def attributes(self) -> dict[str, Any]:
        return {
            "requested_target": self.target,
            "controller_target": self.controller_target,
            "learned_offset": self.offset,
            "peak_above_target": round(self.peak, 1),
            "last_overshoot": self.last_overshoot,
        }
