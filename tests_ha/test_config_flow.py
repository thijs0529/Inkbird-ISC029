"""Setup screens, end to end, in a real Home Assistant."""

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar

from custom_components.inkbird_smoker.const import CONF_AREA_ID, DOMAIN


async def _start(hass: HomeAssistant, model: str = "isc027bw"):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    # ISC-027BW is Bluetooth only: straight on to the area question
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"model": model})


async def _finish(hass: HomeAssistant, result, area: dict):
    assert result["step_id"] == "area"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], area)
    assert result["step_id"] == "alerts"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"notify_targets": [], "live_activity_target": "none", "repeat_done_alert": True},
    )
    assert result["step_id"] == "alert_types"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"alert_kinds": ["done", "pit"]}
    )


async def test_bluetooth_only_setup(hass: HomeAssistant) -> None:
    with _no_setup():
        result = await _finish(hass, await _start(hass), {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Inkbird ISC-027BW"
    assert result["data"]["model"] == "isc027bw"
    assert CONF_AREA_ID not in result["data"]
    assert result["options"]["alert_kinds"] == ["done", "pit"]
    assert "Brisket" in result["options"]["presets"]


async def test_area_is_stored_for_the_first_start(hass: HomeAssistant) -> None:
    area = ar.async_get(hass).async_create("Garden")
    with _no_setup():
        result = await _finish(hass, await _start(hass), {CONF_AREA_ID: area.id})
    assert result["data"][CONF_AREA_ID] == area.id


async def test_same_controller_twice_is_refused(hass: HomeAssistant) -> None:
    with _no_setup():
        await _finish(hass, await _start(hass), {})
        result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


def _no_setup():
    """Create the entry without starting Bluetooth / Wi-Fi connections."""
    from unittest.mock import patch

    return patch("custom_components.inkbird_smoker.async_setup_entry", return_value=True)
