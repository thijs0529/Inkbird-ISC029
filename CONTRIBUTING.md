# Contributing

Thanks for helping! The most useful contributions:

## 🧪 Test a model
Own an ISC-007BW, ISC-027BW or ISC-028-BW? Install the integration, try it and open a
[test report](https://github.com/thijs0529/Inkbird-Smoker-Controller/issues/new/choose) with
the **diagnostics** file. "It works" is valuable too — that is how a model becomes ✅ tested.

## 🐛 Report a bug
Use the [bug report](https://github.com/thijs0529/Inkbird-Smoker-Controller/issues/new/choose)
form and attach the diagnostics. Never post your local key, Tuya keys or IP address.

## 💻 Code
1. Fork, create a branch, make your change.
2. Keep entity unique_ids and the domain unchanged (`tests/test_unique_ids.py` guards them).
   Changing stored settings? Add a step in `migrations.py` and a test.
3. Run the checks:
   ```bash
   pip install pytest ruff
   ruff check . && ruff format --check . && pytest -q tests
   ```
4. Open a pull request with a short description of what and why.

New model profiles live in `models.py`; Bluetooth frames in `frames.py`; Wi-Fi data points
per family (e.g. `dps007.py`).

## 🌍 Translations
Setup and configuration texts are in `custom_components/inkbird_smoker/translations/`.
Copy `en.json` to your language code (e.g. `de.json`) and translate the values; alert texts
are in `messages.py`.
