"""Notices under Settings → Repairs, for problems the user can fix."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN
from .models import FAMILY_TUYA_FRAMES

if TYPE_CHECKING:
    from . import InkbirdConfigEntry

NO_SETTINGS_AFTER = 600  # s connected without a settings frame before we say something


class Repairs:
    """Watches the coordinator and raises / clears repair notices."""

    def __init__(self, hass: HomeAssistant, entry: InkbirdConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._waiting_since: float | None = None

    @property
    def _no_settings_id(self) -> str:
        return f"no_settings_{self.entry.entry_id}"

    @callback
    def update(self) -> None:
        coordinator = self.entry.runtime_data.coordinator
        data = coordinator.data
        waiting = (
            coordinator.model.family == FAMILY_TUYA_FRAMES
            and data.available
            and data.settings_raw is None
        )
        if not waiting:
            self._waiting_since = None
            ir.async_delete_issue(self.hass, DOMAIN, self._no_settings_id)
            return
        now = time.monotonic()
        if self._waiting_since is None:
            self._waiting_since = now
        elif now - self._waiting_since >= NO_SETTINGS_AFTER:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._no_settings_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="no_settings",
                translation_placeholders={"name": self.entry.title},
            )

    @callback
    def clear(self) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, self._no_settings_id)
