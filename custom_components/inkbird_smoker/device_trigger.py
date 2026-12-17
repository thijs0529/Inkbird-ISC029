"""Device triggers: "Inkbird → probe done", "pit off target", … in the automation editor.

They fire on the integration's own alert event, so they follow the alert settings: only the
alert types you switched on in Configure → Alert types, and nothing while Alerts is off.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.components.homeassistant.triggers import event as event_trigger
from homeassistant.const import CONF_DEVICE_ID, CONF_DOMAIN, CONF_PLATFORM, CONF_TYPE
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType

from .const import ALERT_KINDS, DOMAIN, EVENT_ALARM_STOPPED, EVENT_ALERT

ALARM_STOPPED = "alarm_stopped"
TRIGGER_TYPES = [*ALERT_KINDS, ALARM_STOPPED]

TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend({vol.Required(CONF_TYPE): vol.In(TRIGGER_TYPES)})


async def async_get_triggers(hass: HomeAssistant, device_id: str) -> list[dict[str, Any]]:
    return [
        {CONF_PLATFORM: "device", CONF_DOMAIN: DOMAIN, CONF_DEVICE_ID: device_id, CONF_TYPE: kind}
        for kind in TRIGGER_TYPES
    ]


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: TriggerActionType,
    trigger_info: TriggerInfo,
) -> CALLBACK_TYPE:
    if config[CONF_TYPE] == ALARM_STOPPED:
        event_type, event_data = EVENT_ALARM_STOPPED, {CONF_DEVICE_ID: config[CONF_DEVICE_ID]}
    else:
        event_type = EVENT_ALERT
        event_data = {CONF_DEVICE_ID: config[CONF_DEVICE_ID], "kind": config[CONF_TYPE]}
    event_config = event_trigger.TRIGGER_SCHEMA(
        {
            event_trigger.CONF_PLATFORM: "event",
            event_trigger.CONF_EVENT_TYPE: event_type,
            event_trigger.CONF_EVENT_DATA: event_data,
        }
    )
    return await event_trigger.async_attach_trigger(
        hass, event_config, action, trigger_info, platform_type="device"
    )
