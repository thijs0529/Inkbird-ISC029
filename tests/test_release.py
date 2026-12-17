"""manifest.json and CHANGELOG.md must agree, or the release workflow can't publish."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "release_notes", ROOT / "scripts" / "release_notes.py"
)
rn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rn)


def test_manifest_version_has_changelog_section():
    ver = rn.version()
    assert rn.section(ver)
    top = next(
        line[3:].strip()
        for line in (ROOT / "CHANGELOG.md").read_text().splitlines()
        if line.startswith("## ")
    )
    assert top == ver, "newest CHANGELOG section must be the manifest version"


def test_title_is_short_and_clean():
    t = rn.title(rn.version())
    assert t.startswith(f"V{rn.version()} – ") and "*" not in t and len(t) < 80


def test_hacs_and_manifest_are_valid_json():
    json.loads((ROOT / "hacs.json").read_text())
    json.loads(rn.MANIFEST.read_text())
