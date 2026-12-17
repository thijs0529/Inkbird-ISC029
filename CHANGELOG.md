# Changelog

All notable changes. Versions follow [semantic versioning](https://semver.org); entity IDs
and settings are kept across updates (see README → Updates).

## 3.18.2
- 🐛 The new **Regulation off when done** switch from 3.18.0 was not added to the device

## 3.18.1
- 🔎 Setting up / reconfiguring via the Smart Life / Tuya account: Inkbird controllers are listed
  first (🔥) and picked automatically when there is only one. When the account holds no Inkbird
  at all, the step says so and tells you to add the controller in Smart Life first, instead of
  showing only lamps and gateways.

## 3.18.0
- 📟 **ISC-029BW beeps by itself**: probe targets set in Home Assistant (directly or via a preset)
  now also go to the controller, which beeps while the probe is at or above its target. Found
  together with a user on a real unit; probe 1 and 2 confirmed, 3 and 4 follow the same pattern.
  Stopping the alarm in Home Assistant (Seen, app opened, Stop alarm, …) silences the controller too.
- 🏁 **Done is done**: one "done" / "almost done" alert per target — no new alerts when the meat
  cools a little and warms up again; a new target starts over
- 🌀 New switch **Regulation off when done**: the fan stops once every probe reached its target
- ✏️ "Probe N alarm on controller" is now called "Probe N target on controller"

## 3.17.0
- 🔕 **Stop the alarm everywhere**: acknowledging "probe done" (Seen, opening the HA app, the
  *Stop alarm* button) now fires `inkbird_smoker_alarm_stopped`, a new device trigger
  *"Probe done" alarm stopped* and a *stop* action in the blueprint, so a display, speaker or
  lights you alerted can stop too

## 3.16.2
- 🔁 After switching to a replacement controller, Home Assistant no longer offers it again under
  *Discovered*: the integration remembers the new Bluetooth address it found

## 3.16.1
- 🔁 **Replacement controller**: *Configure → Reconfigure* with a new controller now also finds
  its Bluetooth by name and forgets the old unit's saved settings. Entities, history and
  settings in Home Assistant stay the same.

## 3.16.0
- 🌍 **German and French**: setup screens, alerts, Live Activity, device triggers and repair
  notices now also in Deutsch and Français (entity names stay English)
- 🛠️ **Repair notice** under *Settings → Repairs* when an ISC-029BW / ISC-028BW keeps sending
  temperatures but no settings for 10 minutes, with what to do; it disappears by itself
- 🔒 Security policy, Dependabot, removal instructions and a quality-scale self-assessment

## 3.15.1
- 🔧 Uses Home Assistant's new device lookup (no deprecation warning in the log on HA 2026.12)

## 3.15.0
- 🧩 **Device triggers**: in the automation editor pick *Device → your Inkbird → Probe done*
  (or almost done, pit off target, stall, offline, cook finished). They follow your alert
  settings: only the alert types you switched on, nothing while Alerts is off.
- 📘 **Blueprint** to forward alerts to a speaker, TV, display or lights, with an optional
  louder action for "probe done" — one-click import from the README
- 🏷️ The empty preset now shows as *None* / *Geen* in your own language
- 🧪 Tests now also run against a real Home Assistant, and releases are published automatically

## 3.14.0
- 📍 **Area during setup**: pick where the controller is (e.g. Garden). The device is placed there
  before its entities exist, so the entity IDs get the area right away
  (`sensor.garden_inkbird_isc_029bw_pit`) and don't change when you assign the area afterwards.

## 3.13.1
- ↩️ Pit target shows *unknown* again when the controller reports none (undoes 3.12.1): the
  dashboard shows what the controller says, not an old value

## 3.13.0
- 📱 **Live Activity switch**: shows whether it runs and follows the cook by itself. Switch it off
  and it stays off — no automatic start — until you switch it on again. On the example dashboard.

## 3.12.1
- 🎯 Pit target no longer shows *unknown* when a live frame carries no target: the last known
  target (e.g. from the saved settings) is kept

## 3.12.0
- 🏁 **Live Activity ends when the cook is done** (every probe reached its target) and when you tap
  the "probe is done" alert / open the app. It stays off until you set up a new cook: regulation
  on, another preset, or a new probe or pit target.
- 🔕 Opening the Home Assistant app (e.g. by tapping the alert) still stops the repeating
  critical "done" alerts

## 3.11.0
- 🏷️ **Live Activity shows the preset** as its title (e.g. *Brisket*) instead of *BBQ* when one is
  chosen. iOS can't rename a running activity, so choosing a preset starts a fresh one.

## 3.10.3
- 🤫 **Live Activity updates are silent**: only the start may alert — no more buzzing and lighting
  up the screen on every degree. Updates at most once a minute. Alerts still come through as usual.
  (3.10.2 had this too, but still showed version 3.10.1)

## 3.10.1
- ✏️ Shorter name in Home Assistant: **Inkbird Smoker Controller** (the models are listed in the README)

## 3.10.0
- 📝 **Presets as a to-do list**: add, edit, switch off (tick) and reorder presets right on your
  dashboard — the preset list updates at once, no restart
- 🛡️ **Pit monitoring** switch and **Pit margin** number on the dashboard (same settings as
  Configure → Alert types / Thresholds)
- 📊 Example dashboard (English + 🇳🇱 Dutch) in the familiar layout: Grill · Meat · Status ·
  Cook log · Manage presets, one graph for pit + probes

## 3.9.1
- 🔒 ISC-029BW / ISC-028BW: *Automatic regulation* and *Set pit target* show as unavailable until the
  controller has sent its settings, instead of a switch that only gives an error
- 💬 Clear error in your own language when the controller hasn't sent its settings yet, with what to do

## 3.9.0
- 🧭 **Clearer setup**: short model labels (connection · probes · tested/experimental),
  connection choices with icons, Bluetooth field only when a controller is in range
- 📱 Tip for scanning the QR code when you set up on the same phone
- 🔎 **Finds the controller on your network by itself** when Tuya's LAN broadcast fails
  (scans Home Assistant's own network for the controller)
- 🔔 Alert targets with readable names: 📱 phones by name, 🔔 other notify entities
- 🎨 Icons for every entity, changing with the state (fan off, regulation off, alerts off…)
- 📊 **New example dashboard**: standard cards only, unplugged probes hidden automatically
- 🧪 ISC-027BW marked experimental in the setup

## 3.8.1
- ✏️ Model names written the same everywhere: ISC-029BW · ISC-028BW · ISC-027BW · ISC-007BW
- 🇳🇱 "Find it by its Bluetooth name" is translated too

## 3.8.0
- 🩺 **Download diagnostics** (Settings → Devices & services → ⋮): all raw data, with the
  local key, IP, device ID and Bluetooth address removed
- 🔑 **Re-authentication**: when the controller rejects its local key (e.g. after re-pairing
  in the app), Home Assistant asks you to log in again — entities and settings are kept
- 🔁 **Reconfigure**: new controller, IP address or local key without losing anything
- 🔒 Local key field is masked in the setup screens
- 🧹 Code check (ruff) and formatting in CI; issue templates; contributing guide

## 3.7.0
- 💨 Clear split between **Automatic regulation** and **Fixed speed (no regulation)**
- *Regulation* → **Automatic regulation**, *Fan speed* → **Fan output**
- ISC-007BW over Wi-Fi: **Fan mode** select (Automatic · Fixed speed · Off) — 🧪 untested

## 3.6.0
- 📶 **ISC-007BW over Wi-Fi** incl. fixed fan speed, from tuya-local's data points — 🧪 untested
- Smart Life login also finds controllers that were renamed in the app

## 3.5.0
- 🔄 Safe updates: automatic settings migration, unique_id guard test, auto-update example

## 3.4.0
- 📱 **Smart Life app login (QR code)** — no Tuya developer account needed

## 3.3.0
- 🌍 Alert texts in Home Assistant's language (English, Dutch)
- 📣 Event `inkbird_smoker_alert` for every alert
- 🇳🇱 Dutch setup and configuration screens
- 🐛 Fix: repeating "probe done" alarm (3.2.0)

## 3.2.0
- ☑️ **Alert types**: choose which alerts are sent, separate from where they go

## 3.1.0
- 📉 Experimental **anti-overshoot** for the ISC-027BW

## 3.0.0 / 3.0.1
- New integration domain `inkbird_smoker`; repository renamed to Inkbird-Smoker-Controller

## 2.0.0
- 🔥 **Multi-model**: ISC-029BW, ISC-028BW, ISC-027BW, ISC-007BW, detected automatically

## 1.2.0
- ⏱️ Time to done, 🧱 stall detection, 🚪 lid-open detection, 📒 cook log

## 1.1.x
- First releases for the ISC-029BW: Bluetooth + Wi-Fi, alerts, presets, Live Activity,
  battery and charger status of the wireless probes
