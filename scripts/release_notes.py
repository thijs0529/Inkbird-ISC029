"""Print the release title or notes for the version in manifest.json, taken from CHANGELOG.md.

python scripts/release_notes.py version   -> 3.15.0
python scripts/release_notes.py title     -> V3.15.0 – Device triggers
python scripts/release_notes.py notes     -> the CHANGELOG section (markdown)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "custom_components" / "inkbird_smoker" / "manifest.json"
CHANGELOG = ROOT / "CHANGELOG.md"


def version() -> str:
    return json.loads(MANIFEST.read_text())["version"]


def section(ver: str) -> str:
    text = CHANGELOG.read_text()
    m = re.search(rf"^## {re.escape(ver)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        raise SystemExit(f"CHANGELOG.md has no '## {ver}' section")
    return m.group(1).strip()


def title(ver: str) -> str:
    first = next(line for line in section(ver).splitlines() if line.startswith("- "))
    text = re.sub(r"[*`]", "", first[2:])  # no markdown
    text = re.sub(r"^[^\w(]+", "", text)  # no leading emoji
    text = re.split(r"[:—(]| - ", text)[0].strip().rstrip(".")
    if len(text) > 60:
        text = text[:57].rsplit(" ", 1)[0] + "…"
    return f"V{ver} – {text[:1].upper()}{text[1:]}"


if __name__ == "__main__":
    ver = version()
    what = sys.argv[1] if len(sys.argv) > 1 else "notes"
    if what == "version":
        print(ver)
    elif what == "title":
        print(title(ver))
    else:
        print(section(ver) + "\n\nUpdate via HACS — entities and settings are kept.")
