"""Config entry migrations: settings from older versions keep working after an update.

How to change stored settings in a future version:
1. Bump CONFIG_MINOR_VERSION (compatible change) or CONFIG_VERSION (breaking).
2. Add a step below that turns the old data/options into the new form.
3. Add a test in tests/test_migrations.py.
Never change the domain or entity unique_ids: tests/test_unique_ids.py guards them.
"""

from __future__ import annotations

from typing import Any

from .const import (
    CONF_MODEL,
    DEFAULT_NEAR_DONE_OFFSET,
    DEFAULT_OFFLINE_MINUTES,
    DEFAULT_PIT_DEVIATION,
    DEFAULT_PIT_DEVIATION_MINUTES,
    DEFAULT_PRESETS,
    OPT_NEAR_DONE_OFFSET,
    OPT_OFFLINE_MINUTES,
    OPT_PIT_DEVIATION,
    OPT_PIT_DEVIATION_MINUTES,
    OPT_PRESETS,
)
from .models import DEFAULT_MODEL

CONFIG_VERSION = 1
CONFIG_MINOR_VERSION = 2

_OPTION_DEFAULTS = {
    OPT_PRESETS: DEFAULT_PRESETS,
    OPT_NEAR_DONE_OFFSET: DEFAULT_NEAR_DONE_OFFSET,
    OPT_PIT_DEVIATION: DEFAULT_PIT_DEVIATION,
    OPT_PIT_DEVIATION_MINUTES: DEFAULT_PIT_DEVIATION_MINUTES,
    OPT_OFFLINE_MINUTES: DEFAULT_OFFLINE_MINUTES,
}


def migrate(
    version: int, minor: int, data: dict[str, Any], options: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], int, int] | None:
    """Return (data, options, version, minor) in the current format, or None if impossible."""
    if version > CONFIG_VERSION:
        return None  # made by a newer version (downgrade): leave it alone
    data, options = dict(data), dict(options)

    if version == 1 and minor < 2:
        # 1.2: the model is stored (multi-model support); older entries are ISC-029BW.
        # Missing alert/threshold options get their defaults; existing ones are kept.
        data.setdefault(CONF_MODEL, DEFAULT_MODEL)
        for key, value in _OPTION_DEFAULTS.items():
            options.setdefault(key, value)
        minor = 2

    return data, options, CONFIG_VERSION, minor
