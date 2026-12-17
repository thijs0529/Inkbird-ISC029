<p align="center">
  <img src="custom_components/inkbird_smoker/brand/icon.png" width="96" alt="Inkbird Smoker Controller">
</p>

<h1 align="center">Inkbird Smoker Controller for Home Assistant</h1>

<p align="center">
  <b>ISC-029BW · ISC-028BW · ISC-027BW · ISC-007BW</b><br>
  Local Bluetooth + Wi-Fi · pit control · probe alerts · HACS
</p>

<p align="center">
  <a href="https://hacs.xyz/docs/faq/custom_repositories"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg" alt="HACS"></a>
  <a href="https://github.com/thijs0529/Inkbird-Smoker-Controller/releases"><img src="https://img.shields.io/github/v/release/thijs0529/Inkbird-Smoker-Controller" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="MIT"></a>
  <a href="https://community.home-assistant.io/t/inkbird-smoker-controller-local-integration-for-isc-029bw-isc-028-bw-isc-027bw-and-isc-007bw-hacs/1040013"><img src="https://img.shields.io/badge/Forum-Home%20Assistant-41BDF5.svg" alt="Forum"></a>
</p>

> **Unofficial** — not affiliated with or endorsed by Inkbird.

One integration for INKBIRD BBQ, smoker and kamado controllers. It recognises your model
and only creates what that model has.

<sub>🔎 Also known as: ISC-029-BW · ISC029BW · ISC-028-BW · ISC028 · ISC-027BW 2.0 · S27 · ISC007BW —
Inkbird smoker fan controller / BBQ temperature controller for Kamado Joe, Big Green Egg,
Primo, Vision Grill, Weber and other kamado and charcoal grills.</sub>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=thijs0529&repository=Inkbird-Smoker-Controller&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=inkbird_smoker"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Add integration"></a>
</p>

**Contents** — [Features](#-features) · [Models](#-supported-models) ·
[Installation](#-installation) · [Updates](#-updates) · [Connecting](#-connecting-your-model) ·
[Alerts](#-alerts--presets) · [Entities](#-entities) · [FAQ](#-faq--troubleshooting) ·
[Roadmap](#%EF%B8%8F-roadmap) · [Changelog](CHANGELOG.md)

---

## ✨ Features

- 🌡️ **Pit + meat probes** — live via Bluetooth, Wi-Fi as fallback
- 🎯 **Pit target** — read and set
- 🔄 **Automatic fan regulation** — start / stop, current fan output in %
- 🔔 **Probe done alerts** — critical on phones, repeats until you tap *Seen*
- ⏱️ **Time to done** — estimated per probe
- 🧱 **Stall detection** — alert at start and end (wrap time!)
- 🚪 **Lid open detection** — no false "pit off target" alerts
- 📒 **Cook log** — last 20 cooks + summary notification
- 🍖 **Presets** — pit + core target in one tap
- 📱 **Live Activity** (iOS) / **Live Update** (Android) on the lock screen — quiet updates, preset name as title, ends by itself when the cook is done
- 🔋 **Wireless probes** — battery and *in charger* (ISC-029BW)
- 📟 **Alarm in the controller** — beeps without Home Assistant (ISC-027BW, ISC-007BW)
- 📉 **Anti-overshoot** 🧪 — HA steers the pit target and learns per cook (ISC-027BW)
- 📡 **No cloud while cooking** — fully local

> 💨 **How the fan works** — two different things, never mixed:
>
> | | What it does | Models |
> |---|---|---|
> | 🔄 **Automatic regulation** | The Inkbird decides when and how hard the fan blows to reach the pit target | all |
> | 🔒 **Fixed speed (no regulation)** | The fan runs at the speed you set; the Inkbird does **not** regulate | ISC-007BW over Wi-Fi (🧪 untested) |
>
> *Fan output* shows what the fan is doing right now.

---

## 🔥 Supported models

| | Model | Connection | Probes | Status |
|---|---|---|---|---|
| 🟢 | **ISC-029BW** | 🔵 Bluetooth + 📶 Wi-Fi | pit + 2 wired + 2 wireless | ✅ tested |
| 🟡 | **ISC-028BW** | 🔵 Bluetooth + 📶 Wi-Fi | pit + wired | 🧪 experimental |
| 🟡 | **ISC-027BW** | 🔵 Bluetooth (📶 Wi-Fi not yet) | pit + 3 | 🧪 protocol by [777Timo](https://github.com/777Timo/inkbird-ble-ha) |
| 🟡 | **ISC-007BW** | 🔵 Bluetooth + 📶 Wi-Fi (Wi-Fi untested) | pit + 2 | 🧪 protocol from the [HA forum](https://community.home-assistant.io/t/inkbird-isc-007bw-bbq-controller-via-bluetooth/598855) |

All models have Bluetooth **and** Wi-Fi. ISC-027BW: only Bluetooth is supported so far.
ISC-007BW: Wi-Fi is new and **untested on real hardware** — it is built on the data points
published by [tuya-local](https://github.com/make-all/tuya-local).

🧪 = works on paper, not yet confirmed on hardware. Own one? Open an
[test report](https://github.com/thijs0529/Inkbird-Smoker-Controller/issues/new/choose) with the **diagnostics** file.

💬 Questions and experiences: [Home Assistant forum topic](https://community.home-assistant.io/t/inkbird-smoker-controller-local-integration-for-isc-029bw-isc-028-bw-isc-027bw-and-isc-007bw-hacs/1040013)

---

## 📦 Installation

Click **Open in HACS** above, or manually:

1. HACS → **⋮ → Custom repositories**
2. URL `thijs0529/Inkbird-Smoker-Controller`, category **Integration** → **Add**
3. Search **Inkbird Smoker Controller** → **Download**
4. Restart Home Assistant
5. **Settings → Devices & services** — your controller shows up as *Discovered*,
   or use **Add integration → Inkbird Smoker Controller**

**Requirements**

- 🔵 A **connectable** Bluetooth adapter on the HA host, or an
  [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html) with `active: true`
- ⚠️ Shelly devices only scan passively and **cannot** connect

## 🔄 Updates

New versions show up under **Settings → Updates** — install, restart, done.
Your settings, entities, dashboards and cook log are kept: entity IDs never change,
and settings from older versions are migrated automatically.

<details>
<summary>Install updates automatically (optional)</summary>

<br>

```yaml
automation:
  - alias: Update Inkbird Smoker Controller automatically
    triggers:
      - trigger: state
        entity_id: update.inkbird_smoker_controller_update
        to: "on"
    actions:
      - action: update.install
        target:
          entity_id: update.inkbird_smoker_controller_update
      - action: homeassistant.restart
```

Check the entity ID under **Settings → Entities** (search for *Inkbird Smoker Controller*).
Tip: restart at a quiet moment, not during a cook — add a condition on the *Cook log*
sensor not being `cooking`.

</details>

---

### 🗑️ Removing

1. **Settings → Devices & services → Inkbird Smoker Controller → ⋮ → Delete**
2. **HACS → Inkbird Smoker Controller → ⋮ → Remove**, then restart Home Assistant
3. Remove the example dashboard and any automations / blueprints you made with it

The controller keeps working with the Inkbird / Smart Life app; nothing on it is changed.

## 🔌 Connecting your model

<details>
<summary><b>🟢 ISC-029BW</b> — Bluetooth + Wi-Fi</summary>

<br>

1. Pair the controller in **Smart Life** or **Tuya Smart** (not the INKBIRD app).
2. Add the integration → model **ISC-029BW** (pre-selected when in range).
3. Choose a connection:

| Option | You need |
|---|---|
| 📱 **Smart Life app login** ⭐ | Your app's **User code**, then scan a QR code — no developer account |
| 📶 Tuya IoT project | Access ID + Secret of a free Tuya IoT project (see below) |
| ✍️ Manual | IP address, device ID, local key |
| 🔵 Bluetooth only | Nothing — but pit target / regulation need one Wi-Fi link first |

**📱 Smart Life app login**

1. In **Smart Life** / **Tuya Smart**: **Me → ⚙️ Settings → Account and Security → User Code**
2. Enter that code in Home Assistant, scan the QR code with the app and confirm
   > 📱 Setting up Home Assistant on the same phone? Open the setup on a computer or tablet,
   > or take a screenshot of the QR code and show it on a second screen.
3. The controller, its device ID and local key are found automatically (nothing is stored)

<details>
<summary>📶 Tuya IoT project (alternative)</summary>

<br>

1. [platform.tuya.com](https://platform.tuya.com) → **Cloud → Development → Create Cloud Project**
   (*Smart Home*, data center of your app account — Europe: *Central Europe*)
2. **Devices → Link App Account** → scan the QR code with Smart Life
3. Paste **Access ID** + **Access Secret** in the setup dialog (used once, not stored)

</details>

> ⚠️ Removing the controller from Smart Life: **never choose "erase data"**. It can wipe
> the controller's configuration (blank display, no fan). Re-pairing also changes the
> local key → use **Reconfigure**.

</details>

<details>
<summary><b>🟡 ISC-028BW</b> — Bluetooth + Wi-Fi</summary>

<br>

Same steps as the **ISC-029BW**: pair in Smart Life / Tuya Smart, add the integration,
pick **ISC-028BW** and choose *Smart Life app login*, *Tuya IoT project*, *Manual* or
*Bluetooth only*.

No wireless probes, so no battery / charger entities.

</details>

<details>
<summary><b>🟡 ISC-027BW</b> — Bluetooth (Wi-Fi not supported yet)</summary>

<br>

1. **Disconnect the INKBIRD app** (the controller allows one Bluetooth connection).
2. Add the integration → model **ISC-027BW** (pre-selected when in range, name `S27…`).
3. Done — no account or key needed.

📟 Set **Probe N alarm on controller** to let the controller beep by itself (0 = off).

**📉 Anti-overshoot (experimental)**

The ISC-027BW tends to blow at full speed until the pit target and then overshoot,
especially on a kamado. Switch on **Anti-overshoot** and set your pit target as usual:

| Phase | What happens |
|---|---|
| ⬇️ Approaching | Controller gets a lower target (your target − learned offset, start 12 °C) |
| 🪜 Stepping up | +3 °C every 2 min, only while the pit rises < 1 °C/min |
| 🎯 Holding | Controller has your real target |
| 🛑 Brake | Pit ≥ 8 °C above target → fan off until within 2 °C |

After each cook the overshoot is measured and the offset adjusts (4–30 °C). The
**Anti-overshoot** sensor shows the phase, the learned offset and the last overshoot.
Your pit target number keeps showing *your* target; *Pit target* shows what the
controller currently has. Pit-deviation alerts use your target.

> Still light only a small amount of charcoal: no controller can take back heat that is
> already in the fire.

</details>

<details>
<summary><b>🟡 ISC-007BW</b> — Bluetooth + Wi-Fi (Wi-Fi untested)</summary>

<br>

> 🧪 **Wi-Fi for the ISC-007BW is untested on real hardware.** It is built on the data
> points from tuya-local's ISC-007BW profile. Please report how it works in an issue.

**Wi-Fi** (recommended for range)

1. Pair the controller in **Smart Life** / **Tuya Smart** (not the INKBIRD app).
2. Add the integration → model **ISC-007BW** → **Smart Life app login** (or Tuya IoT
   project / Manual).

**Bluetooth only**

1. **Disconnect the INKBIRD app**.
2. Add the integration → model **ISC-007BW** → **Bluetooth only**. No account or key needed.

📟 Set **Probe 1/2 alarm on controller** to let the controller beep by itself (0 = off).

💨 Over Wi-Fi the fan has a **Fan mode** instead of a switch: *Automatic (regulation)*,
*Fixed speed (no regulation)* or *Off*. Setting **Fixed fan speed** switches to fixed mode;
choose *Automatic* to let the Inkbird regulate again. 🧪 Untested.

</details>

---

## 🔔 Alerts & presets

| | |
|---|---|
| 📲 Alert targets | *Where* alerts go — phones, TVs, displays (any notify target) |
| ☑️ Alert types | *Which* alerts are sent — tick them on or off |
| 🚨 Probe done | Critical alert, 3× every 3 s, then 30 s pause, until *Seen* / *Stop alarm* / probe pulled |
| ⏳ Almost done | Includes the expected done time |
| 🧱 Stall | Alert at start and end |
| 🌡️ Pit off target | Paused while the lid is open |
| 📒 Cook finished | Summary notification + event `inkbird_smoker_cook_finished` |
| 📣 Every alert | Device trigger, blueprint and event `inkbird_smoker_alert` for your own automations |

Both are asked during setup and can be changed under **Configure → Alert targets / Alert types**.
Alert texts and setup screens follow the language of Home Assistant: English, Dutch, German or French.

**Your own automations** — every alert can start an automation, and only the alert types you
switched on do (nothing while *Alerts* is off):

- 🧩 **Device triggers**: *Automation → Add trigger → Device → your Inkbird* →
  *Probe done*, *Probe almost done*, *Pit off target*, *Stall*, *Controller offline*, *Cook finished*
- 📘 **Blueprint** — forward every alert to a speaker, TV, display or lights, with an optional
  louder action for "probe done":

  [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fthijs0529%2FInkbird-Smoker-Controller%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Finkbird_smoker%2Fforward_alerts.yaml)

- 📣 **Event** `inkbird_smoker_alert` with `device_id`, `kind` (`done` · `near_done` · `stall` ·
  `pit` · `offline` · `cook`), `probe`, `title`, `message`, `critical`:

```yaml
automation:
  - alias: BBQ alert on the living room display
    triggers:
      - trigger: event
        event_type: inkbird_smoker_alert
    actions:
      - action: notify.send_message
        target:
          entity_id: notify.living_room_display
        data:
          title: "{{ trigger.event.data.title }}"
          message: "{{ trigger.event.data.message }}"
```

**Presets** — pit + core target in one tap
- 📱 **Live Activity** (iOS) / **Live Update** (Android) on the lock screen — quiet updates, preset name as title, ends by itself when the cook is done
- 🔋 **Wireless probes** — battery and *in charger* (ISC-029BW)
- 📟 **Alarm in the controller** — beeps without Home Assistant (ISC-027BW, ISC-007BW)
- 📉 **Anti-overshoot** 🧪 — HA steers the pit target and learns per cook (ISC-027BW)
- 📡 **No cloud while cooking** — fully local

> 💨 **How the fan works** — two different things, never mixed:
>
> | | What it does | Models |
> |---|---|---|
> | 🔄 **Automatic regulation** | The Inkbird decides when and how hard the fan blows to reach the pit target | all |
> | 🔒 **Fixed speed (no regulation)** | The fan runs at the speed you set; the Inkbird does **not** regulate | ISC-007BW over Wi-Fi (🧪 untested) |
>
> *Fan output* shows what the fan is doing right now.

---

## 🔥 Supported models

| | Model | Connection | Probes | Status |
|---|---|---|---|---|
| 🟢 | **ISC-029BW** | 🔵 Bluetooth + 📶 Wi-Fi | pit + 2 wired + 2 wireless | ✅ tested |
| 🟡 | **ISC-028BW** | 🔵 Bluetooth + 📶 Wi-Fi | pit + wired | 🧪 experimental |
| 🟡 | **ISC-027BW** | 🔵 Bluetooth (📶 Wi-Fi not yet) | pit + 3 | 🧪 protocol by [777Timo](https://github.com/777Timo/inkbird-ble-ha) |
| 🟡 | **ISC-007BW** | 🔵 Bluetooth + 📶 Wi-Fi (Wi-Fi untested) | pit + 2 | 🧪 protocol from the [HA forum](https://community.home-assistant.io/t/inkbird-isc-007bw-bbq-controller-via-bluetooth/598855) |

All models have Bluetooth **and** Wi-Fi. ISC-027BW: only Bluetooth is supported so far.
ISC-007BW: Wi-Fi is new and **untested on real hardware** — it is built on the data points
published by [tuya-local](https://github.com/make-all/tuya-local).

🧪 = works on paper, not yet confirmed on hardware. Own one? Open an
[test report](https://github.com/thijs0529/Inkbird-Smoker-Controller/issues/new/choose) with the **diagnostics** file.

💬 Questions and experiences: [Home Assistant forum topic](https://community.home-assistant.io/t/inkbird-smoker-controller-local-integration-for-isc-029bw-isc-028-bw-isc-027bw-and-isc-007bw-hacs/1040013)

---

## 📦 Installation

Click **Open in HACS** above, or manually:

1. HACS → **⋮ → Custom repositories**
2. URL `thijs0529/Inkbird-Smoker-Controller`, category **Integration** → **Add**
3. Search **Inkbird Smoker Controller** → **Download**
4. Restart Home Assistant
5. **Settings → Devices & services** — your controller shows up as *Discovered*,
   or use **Add integration → Inkbird Smoker Controller**

**Requirements**

- 🔵 A **connectable** Bluetooth adapter on the HA host, or an
  [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html) with `active: true`
- ⚠️ Shelly devices only scan passively and **cannot** connect

## 🔄 Updates

New versions show up under **Settings → Updates** — install, restart, done.
Your settings, entities, dashboards and cook log are kept: entity IDs never change,
and settings from older versions are migrated automatically.

<details>
<summary>Install updates automatically (optional)</summary>

<br>

```yaml
automation:
  - alias: Update Inkbird Smoker Controller automatically
    triggers:
      - trigger: state
        entity_id: update.inkbird_smoker_controller_update
        to: "on"
    actions:
      - action: update.install
        target:
          entity_id: update.inkbird_smoker_controller_update
      - action: homeassistant.restart
```

Check the entity ID under **Settings → Entities** (search for *Inkbird Smoker Controller*).
Tip: restart at a quiet moment, not during a cook — add a condition on the *Cook log*
sensor not being `cooking`.

</details>

---

## 🔌 Connecting your model

<details>
<summary><b>🟢 ISC-029BW</b> — Bluetooth + Wi-Fi</summary>

<br>

1. Pair the controller in **Smart Life** or **Tuya Smart** (not the INKBIRD app).
2. Add the integration → model **ISC-029BW** (pre-selected when in range).
3. Choose a connection:

| Option | You need |
|---|---|
| 📱 **Smart Life app login** ⭐ | Your app's **User code**, then scan a QR code — no developer account |
| 📶 Tuya IoT project | Access ID + Secret of a free Tuya IoT project (see below) |
| ✍️ Manual | IP address, device ID, local key |
| 🔵 Bluetooth only | Nothing — but pit target / regulation need one Wi-Fi link first |

**📱 Smart Life app login**

1. In **Smart Life** / **Tuya Smart**: **Me → ⚙️ Settings → Account and Security → User Code**
2. Enter that code in Home Assistant, scan the QR code with the app and confirm
   > 📱 Setting up Home Assistant on the same phone? Open the setup on a computer or tablet,
   > or take a screenshot of the QR code and show it on a second screen.
3. The controller, its device ID and local key are found automatically (nothing is stored)

<details>
<summary>📶 Tuya IoT project (alternative)</summary>

<br>

1. [platform.tuya.com](https://platform.tuya.com) → **Cloud → Development → Create Cloud Project**
   (*Smart Home*, data center of your app account — Europe: *Central Europe*)
2. **Devices → Link App Account** → scan the QR code with Smart Life
3. Paste **Access ID** + **Access Secret** in the setup dialog (used once, not stored)

</details>

> ⚠️ Removing the controller from Smart Life: **never choose "erase data"**. It can wipe
> the controller's configuration (blank display, no fan). Re-pairing also changes the
> local key → use **Reconfigure**.

</details>

<details>
<summary><b>🟡 ISC-028BW</b> — Bluetooth + Wi-Fi</summary>

<br>

Same steps as the **ISC-029BW**: pair in Smart Life / Tuya Smart, add the integration,
pick **ISC-028BW** and choose *Smart Life app login*, *Tuya IoT project*, *Manual* or
*Bluetooth only*.

No wireless probes, so no battery / charger entities.

</details>

<details>
<summary><b>🟡 ISC-027BW</b> — Bluetooth (Wi-Fi not supported yet)</summary>

<br>

1. **Disconnect the INKBIRD app** (the controller allows one Bluetooth connection).
2. Add the integration → model **ISC-027BW** (pre-selected when in range, name `S27…`).
3. Done — no account or key needed.

📟 Set **Probe N alarm on controller** to let the controller beep by itself (0 = off).

**📉 Anti-overshoot (experimental)**

The ISC-027BW tends to blow at full speed until the pit target and then overshoot,
especially on a kamado. Switch on **Anti-overshoot** and set your pit target as usual:

| Phase | What happens |
|---|---|
| ⬇️ Approaching | Controller gets a lower target (your target − learned offset, start 12 °C) |
| 🪜 Stepping up | +3 °C every 2 min, only while the pit rises < 1 °C/min |
| 🎯 Holding | Controller has your real target |
| 🛑 Brake | Pit ≥ 8 °C above target → fan off until within 2 °C |

After each cook the overshoot is measured and the offset adjusts (4–30 °C). The
**Anti-overshoot** sensor shows the phase, the learned offset and the last overshoot.
Your pit target number keeps showing *your* target; *Pit target* shows what the
controller currently has. Pit-deviation alerts use your target.

> Still light only a small amount of charcoal: no controller can take back heat that is
> already in the fire.

</details>

<details>
<summary><b>🟡 ISC-007BW</b> — Bluetooth + Wi-Fi (Wi-Fi untested)</summary>

<br>

> 🧪 **Wi-Fi for the ISC-007BW is untested on real hardware.** It is built on the data
> points from tuya-local's ISC-007BW profile. Please report how it works in an issue.

**Wi-Fi** (recommended for range)

1. Pair the controller in **Smart Life** / **Tuya Smart** (not the INKBIRD app).
2. Add the integration → model **ISC-007BW** → **Smart Life app login** (or Tuya IoT
   project / Manual).

**Bluetooth only**

1. **Disconnect the INKBIRD app**.
2. Add the integration → model **ISC-007BW** → **Bluetooth only**. No account or key needed.

📟 Set **Probe 1/2 alarm on controller** to let the controller beep by itself (0 = off).

💨 Over Wi-Fi the fan has a **Fan mode** instead of a switch: *Automatic (regulation)*,
*Fixed speed (no regulation)* or *Off*. Setting **Fixed fan speed** switches to fixed mode;
choose *Automatic* to let the Inkbird regulate again. 🧪 Untested.

</details>

---

## 🔔 Alerts & presets

| | |
|---|---|
| 📲 Alert targets | *Where* alerts go — phones, TVs, displays (any notify target) |
| ☑️ Alert types | *Which* alerts are sent — tick them on or off |
| 🚨 Probe done | Critical alert, 3× every 3 s, then 30 s pause, until *Seen* / *Stop alarm* / probe pulled |
| ⏳ Almost done | Includes the expected done time |
| 🧱 Stall | Alert at start and end |
| 🌡️ Pit off target | Paused while the lid is open |
| 📒 Cook finished | Summary notification + event `inkbird_smoker_cook_finished` |
| 📣 Every alert | Device trigger, blueprint and event `inkbird_smoker_alert` for your own automations |

Both are asked during setup and can be changed under **Configure → Alert targets / Alert types**.
Alert texts and setup screens follow the language of Home Assistant: English, Dutch, German or French.

**Forward alerts anywhere** — every alert also fires the event `inkbird_smoker_alert`
(`kind`: `done` · `near_done` · `stall` · `pit` · `offline` · `cook`, plus `probe`, `title`,
`message`, `critical`). Use it to show alerts on a wall display, speak them, flash lights:

```yaml
automation:
  - alias: BBQ alert on the living room display
    triggers:
      - trigger: event
        event_type: inkbird_smoker_alert
    actions:
      - action: notify.send_message
        target:
          entity_id: notify.living_room_display
        data:
          title: "{{ trigger.event.data.title }}"
          message: "{{ trigger.event.data.message }}"
```

**Presets** — *Configure → Cook presets*, one per line, `Name: pit / core` in °C:

```
Brisket wrap: 110 / 70
Pulled pork: 110 / 95
```

> iPhone: allow **Critical alerts** and **Live Activities** for the HA app. Long-press the
> notification for the *Seen* button.

---

## 📋 Entities

| Entity | Type | Models |
|---|---|---|
| Pit, Probe 1–N | Sensor | all |
| Pit target | Sensor + Number | all |
| Automatic regulation | Switch | all except 007 over Wi-Fi — starts / stops the automatic mode |
| Fan mode | Select | 007 over Wi-Fi — *Automatic (regulation)* · *Fixed speed (no regulation)* · *Off* (🧪 untested) |
| Fan output | Sensor | all — what the fan does now (read only) |
| Probe N target | Number | all |
| Probe N done at | Sensor | all |
| Probe N stall | Binary sensor | all |
| Lid open | Binary sensor | all |
| Cook log | Sensor | all |
| Preset | Select | all |
| Presets | To-do list | all — add, edit, switch off and reorder presets from the dashboard |
| Live Activity | Switch | all (with a Live Activity phone set) — off by hand = paused until you switch it on |
| Pit monitoring · Pit margin | Switch · Number | all — alert when the pit drifts more than the margin from its target |
| Alerts · Stop alarm | Switch · Button | all |
| Probe N alarm on controller | Number | 027 · 007 |
| Fixed fan speed (no regulation) | Number | 007 over Wi-Fi — sets *Fan mode* to fixed (🧪 untested) |
| Anti-overshoot (experimental) | Switch + Sensor | 027 |
| Probe 3/4 battery · in charger | Sensor · Binary sensor | 029 |
| Connection · Online · Raw data | Diagnostic | all |

### 📊 Example dashboard

[`examples/dashboard.yaml`](examples/dashboard.yaml) · 🇳🇱 [`examples/dashboard_nl.yaml`](examples/dashboard_nl.yaml)
— standard cards only, nothing extra to install:

- 🔥 **Grill** — gauge, automatic regulation, fan, pit target, pit monitoring + margin, preset, one graph of pit + probes
- 🥩 **Meat** — per probe its temperature and target slider, *done at* with °C/h, stall
- 🔋 Wireless probe battery (ISC-029BW) · ℹ️ status · 📒 cook log with the last 10 cooks · 📝 manage presets

Probes that are not plugged in are hidden automatically.

1. **Settings → Dashboards → Add dashboard → New dashboard from scratch**, open it
2. ✏️ → ⋮ → **Raw configuration editor**, paste the file
3. Replace `inkbird_isc_029bw` with the prefix of your entity IDs
   (e.g. `sensor.backyard_inkbird_isc_029bw_pit` → `backyard_inkbird_isc_029bw`)

---

## 🛠️ Protocol notes

<details>
<summary>ISC-029BW / ISC-028BW — Tuya DP + BLE <code>FFF0</code></summary>

<br>

Temperatures °F × 10, little endian, `6000` = no probe, CRC16/Modbus at the end.

| Frame | Where | Content |
|---|---|---|
| Live (27 B) | DP 101 / `FFF2` notify | 5× probe · [10] fan % · [11] regulation · [13–14] pit target · [17/18] battery probe 3/4 · [19/20] in charger |
| Settings (121 B) | DP 102 / `FFF5` write | [0] regulation · [11–12] pit target |

`FFF5` reads return zeros over Bluetooth, so the base frame comes from Wi-Fi.

</details>

<details>
<summary>ISC-027BW — BLE <code>FFF1</code> / <code>FFF2</code> / <code>FFF3</code></summary>

<br>

| Char | Content |
|---|---|
| `FFF2` notify | [0–7] 4× probe · [8] fan % |
| `FFF1` | [0] fan on · [6] speed · CRC [18–19] |
| `FFF3` | [0–1] pit target · [4–9] alarm probe 1–3 (`FFFE` = off) · CRC [18–19] |

</details>

<details>
<summary>ISC-007BW — BLE <code>FFF1</code> / <code>FFF3</code> / <code>FFF6</code></summary>

<br>

| Char | Content |
|---|---|
| `FFF6` notify | [0–5] 3× probe · [6] fan % · [7–8] timer |
| `FFF1` | [0] fan · [1] auto · [5] unit · [6] speed · CRC [11–12] |
| `FFF3` | [3–4] pit target °C · [5–10] alarms °C · CRC [11–12] |

**Wi-Fi (Tuya DPs, untested)** — from tuya-local, product id `s6xz314im2e1glep`

| DP | Content |
|---|---|
| 101 / 102 / 103 | pit / probe 1 / probe 2 °C × 100 |
| 105 | fan output % |
| 106 | regulation 0 / 1 |
| 111 | fan speed setting 0–100 |
| 112 | pit target °C |
| 113 / 114 / 115 | alarm pit / probe 1 / probe 2 °C |

</details>

---

## ❓ FAQ & troubleshooting

<details>
<summary><b>The controller is not found over Bluetooth</b></summary>

<br>

- Close the INKBIRD / Smart Life app: the controller allows **one** Bluetooth connection.
- Home Assistant needs a **connectable** Bluetooth adapter or an
  [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html) with
  `active: true` within ~10 m. **Shelly** devices scan passively and cannot connect.
- Add it manually: **Add integration → Inkbird Smoker Controller** and pick the model.

</details>

<details>
<summary><b>"Controller not found on your network" during setup</b></summary>

<br>

Home Assistant first asks Tuya's LAN broadcast, then scans its own network(s) for port
6668. Still nothing? The controller is asleep or on another network/VLAN: wake it up in
the app, then choose **Manual** and type its IP address (your router shows it — give it a
fixed IP while you're there). Device ID and local key are kept from the login.

</details>

<details>
<summary><b>"Log in again" / it stopped working after re-pairing in the app</b></summary>

<br>

Re-pairing gives the controller a new local key. Home Assistant shows **Re-authenticate**
by itself: log in again with the Smart Life app (QR code). Entities and settings stay.
For a new controller or IP address use **⋮ → Reconfigure**.

</details>

<details>
<summary><b>Never choose "erase data" when removing it from Smart Life</b></summary>

<br>

On an ISC-029BW this wiped the controller's configuration (blank display, no fan control).
Just remove the device without erasing, or re-pair it directly.

</details>

<details>
<summary><b>Pit target or regulation can't be changed over Bluetooth only (029 / 028)</b></summary>

<br>

These models only send their settings over Wi-Fi. Connect Wi-Fi once (Smart Life login);
after that it also works over Bluetooth.

</details>

<details>
<summary><b>The pit overshoots the target</b></summary>

<br>

Light only a little charcoal and keep the top vent small — no controller can take back heat
that is already in the fire. ISC-027BW: try **Anti-overshoot** (experimental).

</details>

<details>
<summary><b>Reporting a problem or testing a new model</b></summary>

<br>

Download the diagnostics (**Settings → Devices & services → Inkbird Smoker Controller →
⋮ → Download diagnostics** — secrets are removed) and attach it to a
[bug report or test report](https://github.com/thijs0529/Inkbird-Smoker-Controller/issues/new/choose).

</details>

---

## 🏅 Quality

Checked against the [Home Assistant integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/):

| | |
|---|---|
| ✅ Setup in the UI | Config flow, Bluetooth discovery, Smart Life QR login, area during setup |
| ✅ Keeps working | Re-authentication, reconfigure (new IP / key / controller), config migrations |
| ✅ Entities | Unique IDs, translated names and states, icons per state, unavailable when offline |
| ✅ Automations | Device triggers, blueprint, events |
| ✅ Support | Diagnostics with secrets removed, repair notices, issue templates, security policy |
| ✅ Languages | English, Dutch, German, French |
| ✅ Tested | Unit tests + tests against a real Home Assistant on every change, hassfest, HACS check, lint, Dependabot |
| ✅ Releases | Automatic from the changelog, semantic versions |
| 🔜 Not yet | Async Tuya library, strict typing, real-hardware confirmation for 028/027/007 — see [`quality_scale.yaml`](custom_components/inkbird_smoker/quality_scale.yaml) |

## 🗺️ Roadmap

- [ ] ISC-029BW: probe alarm in the controller (find where the app stores it)
- [ ] ISC-029BW: full control over Bluetooth only
- [ ] Confirm ISC-028BW and ISC-007BW with diagnostics from owners
- [ ] Wi-Fi for the ISC-027BW (Tuya-based too) — needs a data log from an owner
- [ ] Confirm ISC-007BW over Wi-Fi and its fixed fan speed on real hardware
- [ ] Fixed (manual) fan speed for the other models
- [ ] Anti-overshoot: tune on real cooks, then offer it for the other models

---

## 🙏 Credits

- ISC-027BW protocol — [777Timo/inkbird-ble-ha](https://github.com/777Timo/inkbird-ble-ha) (MIT)
- ISC-007BW protocol — [Home Assistant community](https://community.home-assistant.io/t/inkbird-isc-007bw-bbq-controller-via-bluetooth/598855)
- ISC-007BW Wi-Fi data points — [tuya-local](https://github.com/make-all/tuya-local) device profile (MIT)
- Tuya LAN — [tinytuya](https://github.com/jasonacox/tinytuya)
