"""Cook presets: one per line, "Name: pit / core" in degrees Celsius."""

from __future__ import annotations

import re
from dataclasses import dataclass

_LINE = re.compile(
    r"^\s*(?P<name>[^:]+?)\s*:\s*(?P<pit>\d+(?:[.,]\d+)?)\D+(?P<core>\d+(?:[.,]\d+)?)"
)


@dataclass(frozen=True)
class Preset:
    name: str
    pit: float
    core: float


def parse_presets(text: str) -> list[Preset]:
    """Parse the presets text; lines that don't match are ignored."""
    presets: list[Preset] = []
    seen: set[str] = set()
    for line in (text or "").splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        name = m["name"].strip()
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        presets.append(
            Preset(
                name=name,
                pit=float(m["pit"].replace(",", ".")),
                core=float(m["core"].replace(",", ".")),
            )
        )
    return presets
