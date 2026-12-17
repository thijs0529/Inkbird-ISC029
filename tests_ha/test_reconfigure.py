"""Reconfigure: a replacement controller keeps the entities but drops the old unit's Bluetooth."""

from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.inkbird_smoker.const import DOMAIN

OLD = {
    "model": "isc029bw",
    "ble_address": "A4:C1:38:00:00:01",
    "device_id": "olddevice",
    "host": "192.168.1.10",
    "local_key": "oldkey",
    "protocol_version": "3.4",
}


async def _reconfigure(hass: HomeAssistant, entry, device_id: str):
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "manual"}
    )
    with (
        patch(
            "custom_components.inkbird_smoker.config_flow.test_connection",
            return_value={"dps": {"109": True}},
        ),
        patch("custom_components.inkbird_smoker.async_setup_entry", return_value=True),
    ):
        return await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "host": "192.168.1.20",
                "device_id": device_id,
                "local_key": "newkey",
                "protocol_version": "3.4",
            },
        )


async def test_new_ip_keeps_bluetooth(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=OLD["ble_address"], data=dict(OLD))
    entry.add_to_hass(hass)
    result = await _reconfigure(hass, entry, "olddevice")
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["host"] == "192.168.1.20" and entry.data["ble_address"] == OLD["ble_address"]


async def test_replacement_controller_forgets_old_bluetooth(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=OLD["ble_address"], data=dict(OLD))
    entry.add_to_hass(hass)
    result = await _reconfigure(hass, entry, "newdevice")
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["device_id"] == "newdevice" and entry.data["local_key"] == "newkey"
    assert "ble_address" not in entry.data
    assert entry.unique_id == OLD["ble_address"]  # same entry, same entities


async def test_replacement_is_not_offered_again_by_bluetooth(hass: HomeAssistant) -> None:
    """After a replacement the entry keeps its old unique ID; discovery must not offer the
    new controller's address as a new device."""
    from types import SimpleNamespace

    new_address = "A4:C1:38:00:00:02"
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=OLD["ble_address"],
        data={**OLD, "ble_address": new_address},
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "bluetooth"},
        data=SimpleNamespace(name="ISC-029-BW", address=new_address),
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
