"""Cook analysis (time to done, stall, lid open, cook log) on a synthetic 10 h brisket."""
import math, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'custom_components' / 'inkbird_isc029bw'))
import analysis as a


def brisket(step):
    """Synthetic 10 h brisket: rise, stall 66-71 °C for ~3 h, rise to 95 °C. Lid open at 4 h."""
    t0 = 1_800_000_000.0
    out = []
    T = 0.0
    meat = 5.0
    while T <= 11 * 3600:
        h = T / 3600
        if h < 4:
            meat = 5 + 61 * (1 - math.exp(-h / 1.6)) / (1 - math.exp(-4 / 1.6))   # to 66
        elif h < 7:
            meat = 66 + 5 * (h - 4) / 3                                              # stall 66 -> 71
        elif h < 10:
            meat = 71 + 24 * (h - 7) / 3                                             # to 95
        pit = 110.0
        if 4.0 <= h < 4.03:
            pit = 85.0                                                               # lid open ~2 min
        elif 4.03 <= h < 4.2:
            pit = 85 + (110 - 85) * (h - 4.03) / 0.17
        probe = meat if h < 10.2 else None                                           # pulled at 10.2 h
        out.append((t0 + T, pit, [probe, None, None, None]))
        T += step
    return out


def run(step):
    an = a.CookAnalyzer()
    seen = {"stall_start": None, "stall_end": None, "lid": [], "eta_at_8h": None, "finished": None}
    for ts, pit, meat in brisket(step):
        h = (ts - 1_800_000_000.0) / 3600
        done = an.update(ts, pit, meat, [95, None, None, None], 110, "Brisket gaar")
        an.tick(ts)
        p = an.probes[0]
        if p.stalled and seen["stall_start"] is None:
            seen["stall_start"] = round(h, 2)
        if seen["stall_start"] and not p.stalled and seen["stall_end"] is None and h > 4:
            seen["stall_end"] = round(h, 2)
        if an.lid_open and (not seen["lid"] or seen["lid"][-1][1] is not None):
            seen["lid"].append([round(h, 2), None])
        if not an.lid_open and seen["lid"] and seen["lid"][-1][1] is None:
            seen["lid"][-1][1] = round(h, 2)
        if seen["eta_at_8h"] is None and h >= 8 and p.eta:
            seen["eta_at_8h"] = round((p.eta - 1_800_000_000.0) / 3600, 2)
        if done:
            seen["finished"] = an.log[0]
    return seen, an


def test_bluetooth_and_wifi():
    for step in (1, 69):
        seen, an = run(step)
        print(step, seen)
        assert 3.8 <= seen["stall_start"] <= 4.9, seen
        assert 7.0 <= seen["stall_end"] <= 7.7, seen
        assert len(seen["lid"]) == 1 and seen["lid"][0][0] < 4.05 and seen["lid"][0][1] < 4.25, seen
        assert 9.8 <= seen["eta_at_8h"] <= 10.2, seen            # truly done at 10.0 h
        rec = seen["finished"]
        assert rec and rec["preset"] == "Brisket gaar" and rec["probes_used"] == [1]
        assert 600 <= rec["duration_min"] <= 620 and rec["lid_opened"] == 1
        assert 150 <= rec["probes"]["1"]["stall_min"] <= 260 and rec["probes"]["1"]["max"] >= 94
        # persistence round trip
        b = a.CookAnalyzer(); b.load(an.as_dict()); assert b.log == an.log


def test_short_test_not_logged():
    an = a.CookAnalyzer()
    t = 1_800_000_000.0
    for i in range(0, 300, 5):
        an.update(t + i, 20, [21, None, None, None], [None] * 4)
    for i in range(300, 300 + 15 * 60, 30):
        an.update(t + i, 20, [None] * 4, [None] * 4)
    assert an.cook is None and an.log == []


def test_controller_switched_off():
    an = a.CookAnalyzer()
    t = 1_800_000_000.0
    for i in range(0, 3600, 60):
        an.update(t + i, 110, [40 + i / 360, None, None, None], [60, None, None, None])
    assert an.cook
    assert not an.tick(t + 3600 + 5 * 60)
    assert an.tick(t + 3600 + 11 * 60) and an.log[0]["duration_min"] == 59


if __name__ == "__main__":
    test_bluetooth_and_wifi(); test_short_test_not_logged(); test_controller_switched_off(); print("ok")
