# Inkbird Smoker Controller for Home Assistant

### ISC-029BW · ISC-028-BW · ISC-027BW · ISC-007BW – local Bluetooth + Wi-Fi, HACS

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Release](https://img.shields.io/github/v/release/thijs0529/Inkbird-ISC029)](https://github.com/thijs0529/Inkbird-ISC029/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Home Assistant** custom component for **INKBIRD** BBQ, smoker and kamado temperature
controllers. One integration for several models: it recognises the model from its
Bluetooth name (or its Tuya product name) and only creates what that model has.

Read the pit and meat probes, set the pit target, start or stop the fan regulation, and
get phone alerts when your meat is done, with time-to-done, stall detection, lid-open
detection and a cook log. Fully local at runtime.

> Not affiliated with or endorsed by Inkbird.

## Supported models

| Model | Connection | Probes | Pit target / regulation | Probe alarm in the controller | Status |
|---|---|---|---|---|---|
| **ISC-029BW** | Bluetooth + Wi-Fi (Tuya LAN) | pit + 2 wired + 2 wireless | yes (Bluetooth after one Wi-Fi connection, or Wi-Fi) | not yet (location unknown) | **tested** |
| **ISC-028-BW** | Bluetooth + Wi-Fi (Tuya LAN) | pit + wired | assumed like the ISC-029BW | not yet | experimental |
| **ISC-027BW** | Bluetooth only | pit + 3 | yes | **yes** – the controller beeps by itself | protocol from [777Timo/inkbird-ble-ha](https://github.com/777Timo/inkbird-ble-ha), not tested by me |
| **ISC-007BW** | Bluetooth | pit + 2 | yes | **yes** | experimental, protocol from the [Home Assistant forum](https://community.home-assistant.io/t/inkbird-isc-007bw-bbq-controller-via-bluetooth/598855) |

Have an experimental model? Please open an issue with the attributes of the
**Raw data** sensor (Settings → Entities → *Raw data* → enable), so the profile can be
confirmed or fixed.

## Features

- Pit temperature and the meat probes of your model
- Set the **pit target** and start/stop the controller's **regulation** (the Inkbird
  decides itself when and how hard the fan blows)
- ISC-027BW / ISC-007BW: **probe alarm on the controller** per probe, so it beeps even
  without Home Assistant; presets set it too
- ISC-029BW: battery and **in charger** status of the wireless probes 3 and 4
- Per-probe **core targets** and **cook presets** (pit + core in one tap, editable)
- **Alerts** to any notify target you pick during setup (phones, TVs, displays, …):
  - probe almost done (with expected time), probe done, stall start/end, pit off
    target, controller offline, cook summary
  - "probe done" is a **critical** alert on phones (iPhone: also in silent mode) and
    repeats 3× every 3 s, then pauses 30 s, until you tap **Seen**, open the Home
    Assistant app, press **Stop alarm**, or pull the probe (max 30 min)
- **Time to done** per probe, from how fast the core temperature rises
- **Stall detection** (e.g. brisket around 65–75 °C) with an alert, so you know when to wrap
- **Lid open detection**: no false "pit off target" alert while the lid is open or the
  pit recovers
- **Cook log**: start, duration, preset, max core temperature and stall time of the last
  20 cooks, plus a summary notification when a cook is finished
- Optional **Live Activity** (iOS) / **Live Update** (Android) with all probes on the
  lock screen

## Installation (HACS)

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/thijs0529/Inkbird-ISC029` as *Integration*.
2. Install **Inkbird Smoker Controller** and restart Home Assistant.
3. Settings → Devices & services. If the controller is in Bluetooth range it shows up as
   *Discovered* with its model; otherwise **Add integration → Inkbird Smoker
   Controller** and pick your model.

You need a Bluetooth adapter or an ESPHome Bluetooth proxy with `active: true` near the
controller (passive scanners such as Shelly cannot connect).

### Upgrading from 1.x / 2.x

Since 3.0 the integration domain is `inkbird_smoker` (was `inkbird_isc029bw`), so Home
Assistant sees it as a new integration:

1. Note your settings (alert targets, presets), then remove the old *Inkbird ISC-029BW*
   integration under Settings → Devices & services.
2. Update in HACS and restart Home Assistant.
3. Add **Inkbird Smoker Controller** again (Bluetooth discovery or *Add integration*).
4. Keep the same device name: your entity IDs, dashboards and automations then stay the
   same.

### Wi-Fi (ISC-029BW / ISC-028-BW)

| Option | What you need |
|---|---|
| **Wi-Fi, find it automatically** (recommended) | The controller paired in the **Smart Life** or **Tuya Smart** app, and a free Tuya IoT project. The integration finds the controller, reads its local key and locates it on your network. |
| Wi-Fi, manual | IP address, device ID and local key (e.g. from `python -m tinytuya wizard`). |
| Bluetooth only | Reading works. To change the pit target or regulation these models need one Wi-Fi connection first: their settings can only be read over Wi-Fi. |

Bluetooth is used automatically on top of Wi-Fi whenever Home Assistant can reach the
controller over Bluetooth.

#### Tuya IoT project (one-time, ~5 minutes)

1. Sign up at <https://platform.tuya.com> → **Cloud → Development → Create Cloud
   Project**, development method *Smart Home*, data center matching your app account
   (Europe: *Central Europe*).
2. In the project: **Devices → Link App Account → Add App Account** and scan the QR
   code with the Smart Life app (Me → scan icon).
3. Copy **Access ID** and **Access Secret** from the project overview into the setup
   dialog. They are used once and not stored.

> **Warning:** if you ever remove the controller from Smart Life, do **not** choose
> "erase data". An ISC-029BW lost its configuration that way (blank display, no fan
> control). Removing and re-pairing also changes the local key; use
> *Reconfigure* afterwards.

### Alerts

During setup you pick where alerts go. Mobile app targets get critical / alarm-channel
notifications; other targets (e.g. a notify entity of a TV or wall display) get a normal
notification for the first "done" alert only. Change targets, thresholds and presets
later under **Configure** on the integration.

On an iPhone, the **Seen** button appears when you long-press (or pull down) the
notification. Allow *Critical alerts* and *Live Activities* for the Home Assistant app in
iOS Settings.

### Time to done, stall, lid and cook log

All of this is worked out inside Home Assistant from the temperatures, no extra hardware:

- **Probe N done at** – a timestamp, estimated from the rise over the last 20 minutes. It
  appears about 10 minutes after the probe starts rising and is shown in the "almost done"
  alert.
- **Probe N stall** – on when a probe between 60 and 80 °C rises less than 2 °C in 30
  minutes; off again when it rises 4 °C or more in 30 minutes. You get an alert at both.
- **Lid open** – on when the pit drops 10 °C or more within 3 minutes, until it is back
  within 5 °C of where it was (max 20 minutes). Pit deviation alerts pause meanwhile.
- **Cook log** – a cook starts when a meat probe reads a temperature (wireless probes: out
  of the charger) and is saved 10 minutes after the last probe is removed, or after the
  controller has been off for 10 minutes. Cooks shorter than 10 minutes are not saved. The
  last 20 cooks are in the `history` attribute; the event `inkbird_smoker_cook_finished`
  carries the summary for your own automations.

### Presets

**Configure → Cook presets**, one per line, `Name: pit / core` in °C:

```
Brisket wrap: 110 / 70
Brisket done: 130 / 95
Pulled pork: 110 / 95
```

Choosing a preset sets the pit target on the controller and the core target of all four
probes.

## Entities

| Entity | Models | Notes |
|---|---|---|
| Pit, Probe 1–N | all | °F from the controller, shown in your unit system |
| Pit target / Set pit target | all | read-only sensor and settable number (°C) |
| Regulation | all | start / stop the controller's pit regulation |
| Fan speed | all | % |
| Probe N alarm on controller | ISC-027BW, ISC-007BW | stored in the controller, it beeps by itself; 0 = off |
| Probe 3 / 4 battery, in charger | ISC-029BW | wireless probes |
| Probe N done at | all | estimated time the probe reaches its target |
| Probe N stall | all | probe is in the stall |
| Lid open | all | the lid is open or the pit is recovering from it |
| Cook log | all | `cooking` / `finished` / `none`, current cook and the last 20 cooks |
| Probe N target | all | core targets used for alerts and the Live Activity |
| Preset | all | applies a preset |
| Alerts | all | master switch for alerts and the Live Activity |
| Stop alarm | all | acknowledges a repeating "done" alarm |
| Connection, Online, Raw data | all | diagnostics (Raw data is disabled by default) |

## Protocol notes (reverse engineered)

All values little endian, temperatures °F × 10 unless noted, `6000` = no probe, frames
end with a CRC16/Modbus over the preceding bytes.

**ISC-029BW / ISC-028-BW** (Tuya DPs and BLE service `FFF0`)

- Live frame – Tuya DP 101 / BLE notify `FFF2`, 27 bytes: 5× probe (slot 1 = pit),
  byte 10 fan %, byte 11 regulation on, bytes 13–14 pit target, bytes 17/18 battery %
  of wireless probe 3/4, bytes 19/20 = 1 while probe 3/4 is in the charger.
- Settings frame – Tuya DP 102 / BLE `FFF5`, 121 bytes: byte 0 regulation, bytes 11–12
  pit target. Changed by sending it back with a fresh CRC (Wi-Fi and Bluetooth verified).
  Reading `FFF5` over Bluetooth returns zeros, so the base frame comes from Wi-Fi.
- The controller does beep at a probe target set in the INKBIRD app; where that target
  is stored is not known yet.

**ISC-027BW** (BLE only, from 777Timo/inkbird-ble-ha)

- `FFF2` 20 B: 4× probe (pit + 3), byte 8 fan %.
- `FFF1` 20 B: byte 0 fan on/off, byte 6 fan speed; CRC over bytes 0–17 at 18–19.
- `FFF3` 20 B: bytes 0–1 pit target, bytes 4–9 alarm probe 1–3 (`FFFE` = off); CRC 18–19.

**ISC-007BW** (BLE, from the Home Assistant forum)

- `FFF6` notify: 3× probe (pit + 2), byte 6 fan %, bytes 7–8 timer.
- `FFF1`: byte 0 fan on, 1 auto mode, 5 unit, 6 fan speed, 7 BBQ type; CRC over bytes
  0–10 at 11–12 (matches the example in the forum post).
- `FFF3`: bytes 0–2 probe corrections, 3–4 pit target °C, 5–10 alarms pit / probe 1 /
  probe 2 °C; CRC 11–12.

## Roadmap

1. **ISC-029BW probe alarm on the controller** – find where the INKBIRD app stores
   the probe targets, so the controller beeps by itself (like the ISC-027BW).
2. **ISC-029BW full Bluetooth-only control** – read the settings over Bluetooth
   (characteristics `FFF1` / `FFF3` / `FFF4`) so no Wi-Fi link is ever needed.
3. **Confirm ISC-028-BW and ISC-007BW** with Raw data from owners.
4. More models (ISC-027BW Wi-Fi variants, IBBQ) when logs are available.

Contributions and Raw data logs are very welcome via
[issues](https://github.com/thijs0529/Inkbird-ISC029/issues).

## Credits

- ISC-027BW protocol: [777Timo/inkbird-ble-ha](https://github.com/777Timo/inkbird-ble-ha) (MIT).
- ISC-007BW protocol: the Home Assistant community thread
  [Inkbird ISC-007BW BBQ controller via Bluetooth](https://community.home-assistant.io/t/inkbird-isc-007bw-bbq-controller-via-bluetooth/598855).
- Uses [tinytuya](https://github.com/jasonacox/tinytuya).
