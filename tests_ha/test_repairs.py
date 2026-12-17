"""The 'no settings' repair notice comes and goes by itself."""

from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.inkbird_smoker.const import DOMAIN
from custom_components.inkbird_smoker.models import FAMILY_TUYA_FRAMES
from custom_components.inkbird_smoker.repairs import NO_SETTINGS_AFTER, Repairs


async def test_no_settings_notice(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Inkbird ISC-029BW", data={})
    entry.add_to_hass(hass)
    data = SimpleNamespace(available=True, settings_raw=None)
    entry.runtime_data = SimpleNamespace(
        coordinator=SimpleNamespace(model=SimpleNamespace(family=FAMILY_TUYA_FRAMES), data=data)
    )
    repairs = Repairs(hass, entry)
    issue_id = f"no_settings_{entry.entry_id}"
    issues = ir.async_get(hass)

    with patch("custom_components.inkbird_smoker.repairs.time.monotonic", return_value=0):
        repairs.update()
    assert issues.async_get_issue(DOMAIN, issue_id) is None  # not straight away

    with patch(
        "custom_components.inkbird_smoker.repairs.time.monotonic",
        return_value=NO_SETTINGS_AFTER + 1,
    ):
        repairs.update()
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue is not None and issue.translation_key == "no_settings"

    data.settings_raw = b"\x00" * 121  # settings arrived
    repairs.update()
    assert issues.async_get_issue(DOMAIN, issue_id) is None
