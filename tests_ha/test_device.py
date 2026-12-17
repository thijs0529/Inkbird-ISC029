"""Area placement and device triggers."""

from types import SimpleNamespace

from homeassistant.components import automation
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.inkbird_smoker import _place_device
from custom_components.inkbird_smoker.const import ALERT_KINDS, CONF_AREA_ID, DOMAIN, EVENT_ALERT
from custom_components.inkbird_smoker.device_trigger import async_get_triggers


def _coordinator():
    return SimpleNamespace(device_id="abc123", model=SimpleNamespace(name="ISC-029BW"))


async def test_device_starts_in_the_chosen_area(hass: HomeAssistant) -> None:
    area = ar.async_get(hass).async_create("Garden")
    entry = MockConfigEntry(domain=DOMAIN, data={"model": "isc029bw", CONF_AREA_ID: area.id})
    entry.add_to_hass(hass)
    _place_device(hass, entry, _coordinator())
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "abc123"), entry.entry_id)
    assert device is not None and device.area_id == area.id
    assert CONF_AREA_ID not in entry.data  # only once: later moves are the user's


async def test_no_area_no_device_yet(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"model": "isc029bw"})
    entry.add_to_hass(hass)
    _place_device(hass, entry, _coordinator())
    assert (
        dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "abc123"), entry.entry_id)
        is None
    )


async def test_device_triggers(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"model": "isc029bw"})
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "abc123")}
    )
    triggers = await async_get_triggers(hass, device.id)
    assert sorted(t["type"] for t in triggers) == sorted([*ALERT_KINDS, "alarm_stopped"])

    calls = async_mock_service(hass, "test", "automation")
    assert await async_setup_component(
        hass,
        automation.DOMAIN,
        {
            automation.DOMAIN: [
                {
                    "triggers": {
                        "platform": "device",
                        "domain": DOMAIN,
                        "device_id": device.id,
                        "type": "done",
                    },
                    "actions": {
                        "action": "test.automation",
                        "data": {"message": "{{ trigger.event.data.message }}"},
                    },
                }
            ]
        },
    )
    # another kind, another device: nothing
    hass.bus.async_fire(EVENT_ALERT, {"device_id": device.id, "kind": "pit", "message": "x"})
    hass.bus.async_fire(EVENT_ALERT, {"device_id": "other", "kind": "done", "message": "x"})
    await hass.async_block_till_done()
    assert calls == []
    hass.bus.async_fire(EVENT_ALERT, {"device_id": device.id, "kind": "done", "message": "Done!"})
    await hass.async_block_till_done()
    assert len(calls) == 1 and calls[0].data["message"] == "Done!"
