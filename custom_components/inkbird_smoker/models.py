"""Supported Inkbird smoker controllers and how to talk to them.

Every model gets a profile. The profile decides which entities exist, whether
Wi-Fi (Tuya LAN) is possible and which Bluetooth "family" handles the frames.
Everything computed in Home Assistant (alerts, presets, time to done, stall,
lid open, cook log) works the same for all models.

Internally there are always 5 temperature slots: slot 0 = pit, slots 1-4 =
meat probes. A model with fewer meat probes simply leaves the rest empty.
"""

from __future__ import annotations

from dataclasses import dataclass

# Bluetooth families
FAMILY_TUYA_FRAMES = (
    "tuya_frames"  # ISC-029BW / ISC-028BW: FFF2 live (27 B) + FFF5 settings (121 B)
)
FAMILY_FFF3 = "fff3"  # ISC-027BW: FFF1 fan, FFF2 temps, FFF3 target + alarms (20 B each)
FAMILY_ISC007 = "isc007"  # ISC-007BW: FFF6 temps (notify), FFF1 fan, FFF3 target + alarms


@dataclass(frozen=True)
class Model:
    key: str
    name: str
    family: str
    meat_probes: int
    # meat probe numbers (1-based) that are wireless (battery + charger)
    wireless: tuple[int, ...] = ()
    wifi: bool = False
    # probe alarm temperatures stored in the controller itself (it beeps)
    device_alarms: bool = False
    # Bluetooth advertised local name prefixes
    ble_names: tuple[str, ...] = ()
    # words in the Tuya product name
    tuya_names: tuple[str, ...] = ()
    # experimental anti-overshoot (Home Assistant steers the pit target)
    anti_overshoot: bool = False
    # fixed (manual) fan speed setting (ISC-007BW over Wi-Fi)
    fixed_fan: bool = False
    # Tuya product ids, for detection after the Smart Life / cloud login
    tuya_product_ids: tuple[str, ...] = ()
    # not tested on real hardware yet
    experimental: bool = False
    note: str = ""


MODELS: dict[str, Model] = {
    "isc029bw": Model(
        key="isc029bw",
        name="ISC-029BW",
        family=FAMILY_TUYA_FRAMES,
        meat_probes=4,
        wireless=(3, 4),
        wifi=True,
        ble_names=("ISC-029",),
        tuya_names=("029",),
        note="Bluetooth + Wi-Fi, 2 wired + 2 wireless meat probes. Tested.",
        device_alarms=True,  # probe targets in the settings frame: the controller beeps
    ),
    "isc028bw": Model(
        key="isc028bw",
        name="ISC-028BW",
        family=FAMILY_TUYA_FRAMES,
        meat_probes=4,
        wifi=True,
        ble_names=("ISC-028",),
        tuya_names=("028",),
        experimental=True,
        note="Bluetooth + Wi-Fi, wired probes. Assumed to use the ISC-029BW frames.",
    ),
    "isc027bw": Model(
        key="isc027bw",
        name="ISC-027BW",
        family=FAMILY_FFF3,
        meat_probes=3,
        device_alarms=True,
        anti_overshoot=True,
        experimental=True,
        ble_names=("S27", "ISC-027"),
        tuya_names=("027",),
        note="Bluetooth (Wi-Fi not supported yet), pit probe + 3 meat probes. Protocol from 777Timo/inkbird-ble-ha.",
    ),
    "isc007bw": Model(
        key="isc007bw",
        name="ISC-007BW",
        family=FAMILY_ISC007,
        meat_probes=2,
        device_alarms=True,
        wifi=True,
        fixed_fan=True,
        ble_names=("ISC-007", "ISC007"),
        tuya_names=("007",),
        tuya_product_ids=("s6xz314im2e1glep",),
        experimental=True,
        note="Bluetooth + Wi-Fi (Wi-Fi untested), pit probe + 2 meat probes. Bluetooth protocol from the Home Assistant forum, Wi-Fi data points from tuya-local.",
    ),
}

DEFAULT_MODEL = "isc029bw"


def model_from_ble_name(name: str | None) -> Model | None:
    """Pick the model from the Bluetooth advertised name, if it is one we know."""
    if not name:
        return None
    upper = name.upper()
    for model in MODELS.values():
        if any(upper.startswith(prefix.upper()) for prefix in model.ble_names):
            return model
    return None


def model_from_tuya_product(product_id: str | None) -> Model | None:
    """Pick the model from the Tuya product id."""
    for model in MODELS.values():
        if product_id and product_id in model.tuya_product_ids:
            return model
    return None


def model_from_tuya_name(*names: str | None) -> Model | None:
    """Pick the model from the Tuya device / product name."""
    text = " ".join(n for n in names if n).upper()
    if "ISC" not in text and "INKBIRD" not in text:
        return None
    for model in MODELS.values():
        if any(word.upper() in text for word in model.tuya_names):
            return model
    return None


def get_model(key: str | None) -> Model:
    return MODELS.get(key or "", MODELS[DEFAULT_MODEL])
