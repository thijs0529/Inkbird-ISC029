"""Entity unique_ids must never change: users would lose entities, history and automations.

If this test fails you renamed an entity key. Don't: keep the old key (only the
display name / translation may change). Adding a new entity is fine: add its key here.
"""

import json
import pathlib
import re

PKG = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "inkbird_smoker"

FROZEN = {
    "online",
    "probe_{index + 1}_stall",
    "lid_open",
    "probe_{index + 3}_docked",
    "stop_alarm",
    "pit_target_set",
    "probe_{index + 1}_target",
    "probe_{index + 1}_device_alarm",
    "preset",
    "pit",
    "probe_{slot}",
    "pit_target",
    "fan_speed",
    "source",
    "raw",
    "probe_{index + 3}_battery",
    "probe_{index + 1}_eta",
    "cook_log",
    "anti_overshoot_phase",
    "regulation",
    "alerts",
    "anti_overshoot",
    "fixed_fan_speed",
    "fan_mode",
    "pit_monitoring",
    "pit_margin",
    "presets",
    "live_activity",
    "stop_when_done",
}


def _keys():
    keys = set()
    for path in PKG.glob("*.py"):
        for m in re.finditer(r"super\(\).__init__\(rt,\s*(.+?)\)\n", path.read_text()):
            keys |= set(re.findall(r'f?"([^"]+)"', m.group(1)))
    return keys


def test_unique_id_keys_are_stable():
    keys = _keys()
    removed = FROZEN - keys
    assert not removed, f"unique_id keys removed or renamed: {sorted(removed)}"
    added = keys - FROZEN
    assert not added, f"new unique_id keys, add them to FROZEN: {sorted(added)}"


def test_unique_id_format_and_domain():
    entity = (PKG / "entity.py").read_text()
    assert 'self._attr_unique_id = f"{runtime.coordinator.device_id}_{key}"' in entity
    assert json.loads((PKG / "manifest.json").read_text())["domain"] == "inkbird_smoker"
