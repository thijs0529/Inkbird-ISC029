"""Constants for the Inkbird smoker controller integration."""

from __future__ import annotations

DOMAIN = "inkbird_smoker"
MANUFACTURER = "Inkbird"

# --- config entry data ------------------------------------------------------
CONF_DEVICE_ID = "device_id"
CONF_LOCAL_KEY = "local_key"
CONF_PROTOCOL_VERSION = "protocol_version"
CONF_AREA_ID = "area_id"  # chosen during setup; the device starts in this area
CONF_BLE_ADDRESS = "ble_address"
CONF_MODEL = "model"
CONF_TUYA_REGION = "tuya_region"
CONF_TUYA_ACCESS_ID = "tuya_access_id"
CONF_TUYA_ACCESS_SECRET = "tuya_access_secret"

DEFAULT_PROTOCOL_VERSION = "3.5"
PROTOCOL_VERSIONS = ["3.5", "3.4", "3.3"]
TUYA_REGIONS = {
    "eu": "Central Europe",
    "eu-w": "Western Europe",
    "us": "Western America",
    "us-e": "Eastern America",
    "cn": "China",
    "in": "India",
    "sg": "Singapore",
}

# --- options ----------------------------------------------------------------
CONF_USER_CODE = "user_code"  # Smart Life app user code (QR login)
# fan mode (models with a fixed fan speed setting)
FAN_AUTO, FAN_FIXED, FAN_OFF = "automatic", "fixed", "off"
FAN_MODES = [FAN_AUTO, FAN_FIXED, FAN_OFF]
OPT_NOTIFY_TARGETS = "notify_targets"  # list of "notify.xyz" services / notify entities
OPT_CRITICAL_TARGETS = "critical_targets"  # subset that gets critical (iOS) / alarm (Android)
OPT_LIVE_ACTIVITY_TARGET = "live_activity_target"
OPT_NEAR_DONE_OFFSET = "near_done_offset"
OPT_PIT_DEVIATION = "pit_deviation"
OPT_PIT_DEVIATION_MINUTES = "pit_deviation_minutes"
OPT_OFFLINE_MINUTES = "offline_minutes"
OPT_REPEAT_DONE = "repeat_done_alert"
OPT_PRESETS = "presets"
# which kinds of alerts are sent (key missing = all)
ALERT_KINDS = ["done", "near_done", "stall", "pit", "offline", "cook"]
OPT_ALERT_KINDS = "alert_kinds"
# alerts that by default go to phones only (not TVs, speakers, …)
PHONES_ONLY_KINDS = {"stall", "cook"}

DEFAULT_NEAR_DONE_OFFSET = 5
DEFAULT_PIT_DEVIATION = 15
DEFAULT_PIT_DEVIATION_MINUTES = 5
DEFAULT_OFFLINE_MINUTES = 2

# "Name: pit / core" per line, degrees Celsius
DEFAULT_PRESETS = """Brisket wrap: 110 / 70
Brisket done: 130 / 95
Pulled pork: 110 / 95
Spare ribs: 121 / 93
Beef ribs: 121 / 95
Chicken: 150 / 74
Tri-tip: 110 / 54"""
PRESET_NONE = "none"  # shown as "None" / "Geen" (translated state)

# --- Tuya datapoints (reverse engineered, see README) -------------------------
DP_LIVE = "101"  # base64, 27 bytes: probe temps, grill target, fan, CRC16
DP_SETTINGS = "102"  # base64, 121 bytes: settings incl. fan switch + grill target
DP_STATE = "103"  # int, bit flags
DP_ALL = [DP_LIVE, DP_SETTINGS, DP_STATE, "109", "110", "113"]
GRILL_UNPLUGGED_BIT = 0x0400  # DP 103 bit set while the pit probe (slot 1) is out

PROBE_COUNT = 5  # slot 1 = pit/grill probe, slots 2-5 = meat probes 1-4
MEAT_PROBES = 4

HEARTBEAT_INTERVAL = 10
REFRESH_INTERVAL = 60
RECONNECT_DELAY = 15

# --- Bluetooth --------------------------------------------------------------
BLE_RETRY_INTERVAL = 30

SOURCE_BLUETOOTH = "bluetooth"
SOURCE_WIFI = "wifi"
SOURCE_OFFLINE = "offline"

# --- alerts -----------------------------------------------------------------
REPEAT_BURST = 3  # done-alert: 3 notifications ...
REPEAT_BURST_GAP = 3  # ... 3 s apart ...
REPEAT_PAUSE = 30  # ... then 30 s pause
REPEAT_MAX_MINUTES = 30
ACTION_SEEN_PREFIX = "INKBIRD_SEEN_"

EVENT_COOK_FINISHED = "inkbird_smoker_cook_finished"
EVENT_ALERT = f"{DOMAIN}_alert"  # fired for every alert that is sent
EVENT_ALARM_STOPPED = f"{DOMAIN}_alarm_stopped"  # "probe done" alarm acknowledged / stopped
