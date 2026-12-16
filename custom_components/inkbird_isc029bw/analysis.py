"""Cook analysis for Inkbird smoker controllers: time to done, stall, lid open, cook log.

Pure Python (no Home Assistant imports) so it can be tested on its own.
All temperatures in °C, all times in seconds since the epoch.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

# --- tuning ---------------------------------------------------------------
SAMPLE_EVERY = 15            # s; Bluetooth sends many frames, keep one per 15 s
HISTORY = 45 * 60            # s of probe history kept per probe

ETA_WINDOW = 20 * 60         # s of history used for the rate / time to done
ETA_MIN_SPAN = 8 * 60        # s of data needed before an estimate is given
ETA_MIN_RATE = 1.0           # °C per hour; slower than this = no estimate
ETA_MAX = 24 * 3600          # s; never estimate further ahead than this

STALL_WINDOW = 30 * 60       # s
STALL_MIN_SPAN = 25 * 60     # s of data needed to call a stall
STALL_MIN_TEMP = 60.0        # °C
STALL_MAX_TEMP = 80.0        # °C
STALL_ENTER_RISE = 2.0       # °C or less rise over STALL_WINDOW = stall
STALL_EXIT_RISE = 4.0        # °C or more rise over STALL_WINDOW = stall over
STALL_EXIT_TEMP = 82.0       # °C; above this the stall is over anyway

LID_WINDOW = 3 * 60          # s; a drop within this time counts
LID_DROP = 10.0              # °C drop of the pit
LID_MIN_PIT = 60.0           # °C; ignore while the pit is still heating up
LID_RECOVERED = 5.0          # °C below the pre-drop pit temperature = closed again
LID_MAX = 20 * 60            # s; give up waiting for recovery after this

COOK_END_AFTER = 10 * 60     # s without any meat probe = cook finished
COOK_MIN = 10 * 60           # s; shorter "cooks" (a quick probe test) are not logged
COOK_LOG_MAX = 20            # cooks kept in the log


def _slope(points: list[tuple[float, float]]) -> float | None:
    """Least squares slope (°C per second) of (time, temp) points."""
    n = len(points)
    if n < 3:
        return None
    mt = sum(p[0] for p in points) / n
    mv = sum(p[1] for p in points) / n
    den = sum((p[0] - mt) ** 2 for p in points)
    if den == 0:
        return None
    return sum((p[0] - mt) * (p[1] - mv) for p in points) / den


@dataclass
class ProbeState:
    samples: deque = field(default_factory=deque)  # (ts, °C)
    rate_per_hour: float | None = None
    eta: float | None = None
    stalled: bool = False
    stall_since: float | None = None
    stall_seconds: float = 0.0       # total in the current cook, finished stalls
    max_temp: float | None = None
    last_temp: float | None = None

    def stall_total(self, now: float) -> float:
        extra = now - self.stall_since if self.stalled and self.stall_since else 0.0
        return self.stall_seconds + extra


class CookAnalyzer:
    """Feed it every frame with :meth:`update`; call :meth:`tick` once a minute."""

    def __init__(self, meat_slots: int = 4) -> None:
        self.meat_slots = meat_slots
        self.probes = [ProbeState() for _ in range(meat_slots)]
        self._pit: deque = deque()          # (ts, °C), last LID_WINDOW
        self.lid_open = False
        self.lid_since: float | None = None
        self._lid_ref: float | None = None  # pit temp before the drop
        self.lid_count = 0
        self.cook: dict[str, Any] | None = None
        self.log: list[dict[str, Any]] = []
        self._last_meat_seen: float | None = None
        self._pit_sum = 0.0
        self._pit_n = 0

    # ------------------------------------------------------------------
    def update(
        self,
        now: float,
        pit: float | None,
        meat: list[float | None],
        targets: list[float | None],
        pit_target: float | None = None,
        preset: str | None = None,
    ) -> bool:
        """Process one frame. Returns True when a cook just finished."""
        self._update_lid(now, pit)
        for i in range(self.meat_slots):
            temp = meat[i] if i < len(meat) else None
            target = targets[i] if i < len(targets) else None
            self._update_probe(self.probes[i], now, temp, target)
        return self._update_cook(now, pit, meat, pit_target, preset)

    def tick(self, now: float) -> bool:
        """Finish a cook when no frames arrive any more (controller switched off)."""
        if self.cook and self._last_meat_seen and now - self._last_meat_seen > COOK_END_AFTER:
            return self._finish_cook(self._last_meat_seen)
        return False

    # ------------------------------------------------------------------
    def _update_probe(self, p: ProbeState, now: float, temp: float | None, target: float | None) -> None:
        if temp is None:
            if p.samples:
                p.samples.clear()
            p.rate_per_hour = p.eta = None
            if p.stalled:
                self._end_stall(p, now)
            p.last_temp = None
            return
        p.last_temp = temp
        p.max_temp = temp if p.max_temp is None else max(p.max_temp, temp)
        if not p.samples or now - p.samples[-1][0] >= SAMPLE_EVERY:
            p.samples.append((now, temp))
        while p.samples and now - p.samples[0][0] > HISTORY:
            p.samples.popleft()

        recent = [s for s in p.samples if now - s[0] <= ETA_WINDOW]
        rate = None
        if recent and recent[-1][0] - recent[0][0] >= ETA_MIN_SPAN:
            slope = _slope(recent)
            rate = None if slope is None else slope * 3600
        p.rate_per_hour = None if rate is None else round(rate, 1)
        p.eta = None
        if rate is not None and target is not None and temp < target and rate >= ETA_MIN_RATE:
            ahead = (target - temp) / rate * 3600
            if ahead <= ETA_MAX:
                p.eta = now + ahead

        # stall, with hysteresis
        window = [s for s in p.samples if now - s[0] <= STALL_WINDOW]
        if not window or window[-1][0] - window[0][0] < STALL_MIN_SPAN:
            return
        slope = _slope(window)
        if slope is None:
            return
        rise = slope * STALL_WINDOW
        if not p.stalled:
            if STALL_MIN_TEMP <= temp <= STALL_MAX_TEMP and rise <= STALL_ENTER_RISE and rise > -5:
                p.stalled = True
                p.stall_since = window[0][0]
        elif rise >= STALL_EXIT_RISE or temp > STALL_EXIT_TEMP or temp < STALL_MIN_TEMP - 5:
            self._end_stall(p, now)

    @staticmethod
    def _end_stall(p: ProbeState, now: float) -> None:
        if p.stall_since:
            p.stall_seconds += now - p.stall_since
        p.stalled = False
        p.stall_since = None

    # ------------------------------------------------------------------
    def _update_lid(self, now: float, pit: float | None) -> None:
        if pit is None:
            self._pit.clear()
            self.lid_open = False
            self.lid_since = self._lid_ref = None
            return
        self._pit.append((now, pit))
        while self._pit and now - self._pit[0][0] > LID_WINDOW:
            self._pit.popleft()
        if self.lid_open:
            if (self._lid_ref is not None and pit >= self._lid_ref - LID_RECOVERED) or (
                self.lid_since and now - self.lid_since > LID_MAX
            ):
                self.lid_open = False
                self.lid_since = self._lid_ref = None
            return
        peak = max(t for _, t in self._pit)
        if peak >= LID_MIN_PIT and peak - pit >= LID_DROP:
            self.lid_open = True
            self.lid_since = now
            self._lid_ref = peak
            self.lid_count += 1

    # ------------------------------------------------------------------
    def _update_cook(self, now, pit, meat, pit_target, preset) -> bool:
        present = [i for i, t in enumerate(meat[: self.meat_slots]) if t is not None]
        if present:
            self._last_meat_seen = now
            if self.cook is None:
                self._start_cook(now, preset)
        cook = self.cook
        if cook is None:
            return False
        if preset and preset.lower() not in ("none", ""):
            cook["preset"] = preset
        if pit_target is not None:
            cook["pit_target"] = round(pit_target, 1)
        if pit is not None:
            self._pit_sum += pit
            self._pit_n += 1
            cook["pit_max"] = round(max(cook.get("pit_max") or pit, pit), 1)
            cook["pit_avg"] = round(self._pit_sum / self._pit_n, 1)
        for i in present:
            cook.setdefault("probes_used", [])
            if i + 1 not in cook["probes_used"]:
                cook["probes_used"].append(i + 1)
                cook["probes_used"].sort()
        if not present and self._last_meat_seen and now - self._last_meat_seen > COOK_END_AFTER:
            return self._finish_cook(self._last_meat_seen)
        return False

    def _start_cook(self, now: float, preset: str | None) -> None:
        self.cook = {"start": now, "preset": None, "probes_used": []}
        self._pit_sum, self._pit_n = 0.0, 0
        self.lid_count = 0
        for p in self.probes:
            p.max_temp = p.last_temp
            p.stall_seconds = 0.0
            if p.stalled:
                p.stall_since = now

    def _finish_cook(self, end: float) -> bool:
        cook, self.cook = self.cook, None
        self._last_meat_seen = None
        if not cook:
            return False
        duration = end - cook["start"]
        if duration < COOK_MIN:
            return False
        rec = dict(cook)
        rec["end"] = end
        rec["duration_min"] = round(duration / 60)
        rec["lid_opened"] = self.lid_count
        rec["probes"] = {
            str(i + 1): {
                "max": None if p.max_temp is None else round(p.max_temp, 1),
                "stall_min": round(p.stall_total(end) / 60),
            }
            for i, p in enumerate(self.probes)
            if i + 1 in cook.get("probes_used", [])
        }
        self.log.insert(0, rec)
        del self.log[COOK_LOG_MAX:]
        return True

    # --- for the entities ----------------------------------------------
    def current_cook(self, now: float) -> dict[str, Any] | None:
        if not self.cook:
            return None
        return {
            "start": self.cook["start"],
            "duration_min": round((now - self.cook["start"]) / 60),
            "preset": self.cook.get("preset"),
            "probes_used": self.cook.get("probes_used", []),
            "pit_avg": self.cook.get("pit_avg"),
            "lid_opened": self.lid_count,
            "stall_min": {
                str(i + 1): round(p.stall_total(now) / 60)
                for i, p in enumerate(self.probes)
                if i + 1 in self.cook.get("probes_used", [])
            },
        }

    # --- persistence ----------------------------------------------------
    def as_dict(self) -> dict[str, Any]:
        return {
            "log": self.log,
            "cook": self.cook,
            "last_meat_seen": self._last_meat_seen,
            "pit_sum": self._pit_sum,
            "pit_n": self._pit_n,
            "lid_count": self.lid_count,
            "stall_seconds": [p.stall_seconds for p in self.probes],
            "max_temp": [p.max_temp for p in self.probes],
        }

    def load(self, data: dict[str, Any] | None) -> None:
        if not data:
            return
        self.log = list(data.get("log") or [])[:COOK_LOG_MAX]
        self.cook = data.get("cook")
        self._last_meat_seen = data.get("last_meat_seen")
        self._pit_sum = data.get("pit_sum") or 0.0
        self._pit_n = data.get("pit_n") or 0
        self.lid_count = data.get("lid_count") or 0
        for p, s, m in zip(self.probes, data.get("stall_seconds") or [], data.get("max_temp") or []):
            p.stall_seconds = s or 0.0
            p.max_temp = m
