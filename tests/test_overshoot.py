"""Anti-overshoot guard: phases and learning, on a crude kamado model."""

import importlib.util
import pathlib
import sys

PKG = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "inkbird_smoker"
spec = importlib.util.spec_from_file_location("overshoot", PKG / "overshoot.py")
ov = importlib.util.module_from_spec(spec)
sys.modules["overshoot"] = ov
spec.loader.exec_module(ov)


def simulate(guard, minutes=240):
    """Controller: fan on while below its target. Fire builds up and cools slowly."""
    pit, heat, fan, ctarget, peak = 20.0, 0.0, True, guard.target, 0.0
    for s in range(0, minutes * 60, 10):
        a = guard.update(s, pit)
        if a.controller_target is not None:
            ctarget = a.controller_target
        if a.fan_on is not None:
            fan = a.fan_on
        heat += (0.08 if fan and pit < ctarget else -0.03) * 10 / 60
        heat = max(0.25, min(3.0, heat))
        pit += (heat - (pit - 20) * 0.012) * 10 / 60
        if s > 1200:
            peak = max(peak, pit)
    guard.set_enabled(False)  # end of cook: learn
    return peak


def test_off_is_transparent():
    g = ov.OvershootGuard()
    g.set_target(110)
    a = g.update(0, 50)
    assert a.controller_target is None and a.fan_on is None and g.phase == "off"


def test_phases_and_lower_peak_than_without_guard():
    plain = ov.OvershootGuard()
    plain.set_target(110)
    peak_plain = simulate(plain)
    g = ov.OvershootGuard()
    g.set_target(110)
    g.set_enabled(True)
    assert g.update(0, 20).controller_target == 110 - ov.DEFAULT_OFFSET
    peak = simulate(g)
    assert peak < peak_plain
    assert g.last_overshoot is not None and g.offset > ov.DEFAULT_OFFSET  # learned


def test_learning_is_bounded_and_reduces_peak():
    g = ov.OvershootGuard()
    g.set_target(110)
    peaks = []
    for _ in range(3):
        g.set_enabled(True)
        peaks.append(simulate(g))
    assert ov.MIN_OFFSET <= g.offset <= ov.MAX_OFFSET
    assert peaks[-1] <= peaks[0]


def test_brake_and_release():
    g = ov.OvershootGuard()
    g.set_target(110)
    g.set_enabled(True)
    g.update(0, 109)  # already there -> hold
    assert g.phase == "hold"
    assert g.update(10, 119).fan_on is False and g.phase == "brake"
    assert g.update(20, 115).fan_on is None
    assert g.update(30, 111).fan_on is True and g.phase == "hold"


def test_lid_open_changes_nothing():
    g = ov.OvershootGuard()
    g.set_target(110)
    g.set_enabled(True)
    g.update(0, 109)
    assert g.update(10, 60, lid_open=True).controller_target is None
    assert g.phase == "hold"


def test_persistence_roundtrip():
    g = ov.OvershootGuard(offset=17.5, last_overshoot=9.0)
    h = ov.OvershootGuard()
    h.load(g.as_dict())
    assert h.offset == 17.5 and h.last_overshoot == 9.0
