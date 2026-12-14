# INKBIRD ISC-029 / ISC-029BW – Home Assistant integration (HACS)

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Release](https://img.shields.io/github/v/release/thijs0529/Inkbird-ISC029)](https://github.com/thijs0529/Inkbird-ISC029/releases)

**Home Assistant** custom component for the **INKBIRD ISC-029BW** (ISC-029, ISC-029-BW)
Wi-Fi + Bluetooth BBQ, smoker and kamado temperature controller. Read the pit and meat
probes, set the pit target, start or stop the fan regulation and get phone alerts when
your meat is done. Installation via **HACS** in a few minutes.

Fully local at runtime: Bluetooth when the controller is in range, Wi-Fi (Tuya LAN
protocol) everywhere else, switching automatically. No Inkbird cloud needed while cooking.

> Not affiliated with or endorsed by Inkbird.

## Features

- Pit temperature and four meat probes (Bluetooth: every change, Wi-Fi: every ~69 s)
- Set the **pit target** and start/stop the controller's **regulation** (the Inkbird
  decides itself when and how hard the fan blows)
- Fan speed, battery of the wireless probes 3 and 4, connection (Bluetooth / Wi-Fi / offline)
- Per-probe **core targets** and **cook presets** (pit + core in one tap, editable)
- **Alerts** to any notify target you pick during setup (phones, TVs, displays, …):
  - probe almost done, probe done, pit off target, controller offline
  - "probe done" is a **critical** alert on phones (iPhone: also in silent mode) and
    repeats 3× every 3 s, then pauses 30 s, until you tap **Seen**, open the Home
    Assistant app, press **Stop alarm**, or pull the probe (max 30 min)
- **Time to done** per probe, from how fast the core temperature rises
- **Stall detection** (e.g. brisket around 65–75 °C) with an alert, so you know when to wrap
- **Lid open detection**: no false "pit off target" alert while the lid is open or the
  pit recovers
- **Cook log**: start, duration, preset, max core temperature and stall time of the last 20
  cooks, plus a summary notification when a cook is finished
- Wireless probes: **in charger** status
- Optional **Live Activity** (iOS) / **Live Update** (Android) with all probes on the
  lock screen

## Installation (HACS)

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/thijs0529/Inkbird-ISC029` as *Integration*.
2. Install **Inkbird ISC-029BW** and restart Home Assistant.
3. Settings → Devices & services. If the controller is in Bluetooth range it shows up as
   *Discovered*; otherwise **Add integration → Inkbird ISC-029BW**.

### Choosing a connection

| Option | What you need |
|---|---|
| **Wi-Fi, find it automatically** (recommended) | The controller paired in the **Smart Life** or **Tuya Smart** app (not the INKBIRD app), and a free Tuya IoT project. The integration finds the controller in your account, reads its local key and locates it on your network. |
| Wi-Fi, manual | IP address, device ID and local key (e.g. from `python -m tinytuya wizard`). |
| Bluetooth only | A Bluetooth adapter or an ESPHome Bluetooth proxy (`active: true`) near the controller. |

Bluetooth is used automatically on top of Wi-Fi whenever Home Assistant can reach the
controller over Bluetooth.

#### Tuya IoT project (one-time, ~5 minutes)

1. Sign up at <https://platform.tuya.com> → **Cloud → Development → Create Cloud
   Project**, development method *Smart Home*, data center matching your app account
   (Europe: *Central Europe*).
2. In the project: **Devices → Link App Account → Add App Account** and scan the QR
   code with the Smart Life app (Me → scan icon).
3. Copy **Access ID** and **Access Secret** from the project overview into the setup
   dialog. They are used once and not stored. The free trial may expire afterwards;
   that does not matter for this integration.

Do not remove and re-pair the controller in the app later: that changes its local key.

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
  last 20 cooks are in the `history` attribute; the event `inkbird_isc029bw_cook_finished`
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

| Entity | Notes |
|---|---|
| Pit, Probe 1–4 | °F from the controller, shown in your unit system |
| Pit target / Set pit target | read-only sensor and settable number (°C) |
| Regulation | start / stop the controller's pit regulation |
| Fan speed | % |
| Probe 3 battery, Probe 4 battery | % of the wireless probes (also while charging in the controller) |
| Probe 3 / 4 in charger | wireless probe sits in the controller's charger |
| Probe 1–4 done at | estimated time the probe reaches its target |
| Probe 1–4 stall | probe is in the stall |
| Lid open | the lid is open or the pit is recovering from it |
| Cook log | `cooking` / `finished` / `none`, with the current cook and the last 20 cooks |
| Probe 1–4 target | core targets used for alerts and the Live Activity |
| Preset | applies a preset |
| Alerts | master switch for alerts and the Live Activity |
| Stop alarm | acknowledges a repeating "done" alarm |
| Connection, Online, Raw data | diagnostics (Raw data is disabled by default) |

An example dashboard is in [`examples/dashboard.yaml`](examples/dashboard.yaml).

## Protocol notes (reverse engineered)

All values little endian; temperatures °F × 10; `6000` = no probe. Binary frames end with
a CRC16/Modbus over the preceding bytes.

- **Live frame** – Tuya DP 101 / BLE notify `FFF2`, 27 bytes: 5× probe (slot 1 = pit),
  byte 10 fan %, byte 11 regulation on, bytes 13–14 pit target, bytes 17 and 18 battery %
  of the wireless probes 3 and 4, bytes 19 and 20 are 1 while probe 3 / 4 sits in the
  charger, CRC. Bits `0x08` / `0x10` of byte 22 clear when a wired
  probe is plugged into input 1 / 2.
- **Settings frame** – Tuya DP 102 / BLE `FFF5`, 121 bytes: byte 0 regulation switch,
  bytes 11–12 pit target, CRC. Settings are changed by sending this frame back with the
  fields changed and a fresh CRC.
- **DP 103** – bit `0x400` set while the pit probe is unplugged.

Writing over Wi-Fi and over Bluetooth (`FFF5`) are both verified; with a Wi-Fi link
present, Wi-Fi is used for writes.

The controller itself has no alarm for the meat probes: changing the values in the settings
frame that look like probe targets (bytes 13–22 and the five 7-byte blocks from byte 55)
did not make it beep. That is why the probe targets and alerts live in Home Assistant.

## Credits

Protocol work builds on the ISC-027BW research in
[777Timo/inkbird-ble-ha](https://github.com/777Timo/inkbird-ble-ha). Uses
[tinytuya](https://github.com/jasonacox/tinytuya).
