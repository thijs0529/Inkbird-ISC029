"""Settings from older versions must survive an update."""

import importlib.util
import pathlib
import sys
import types

PKG = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "inkbird_smoker"


def _load():
    pkg = types.ModuleType("migpkg")
    pkg.__path__ = [str(PKG)]
    sys.modules["migpkg"] = pkg
    mods = {}
    for name in ("const", "models", "migrations"):
        spec = importlib.util.spec_from_file_location(f"migpkg.{name}", PKG / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"migpkg.{name}"] = mod
        spec.loader.exec_module(mod)
        mods[name] = mod
    return mods["migrations"], mods["const"]


def test_1_1_entry_is_upgraded_without_losing_settings():
    mig, const = _load()
    data = {
        "host": "192.168.2.26",
        "device_id": "abc",
        "local_key": "secret",
        "protocol_version": "3.5",
    }
    options = {"notify_targets": ["notify.mobile_app_x"], "near_done_offset": 7}
    new_data, new_options, version, minor = mig.migrate(1, 1, data, options)
    assert (version, minor) == (mig.CONFIG_VERSION, mig.CONFIG_MINOR_VERSION)
    assert {k: new_data[k] for k in data} == data  # nothing lost or changed
    assert new_data["model"] == "isc029bw"
    assert new_options["notify_targets"] == ["notify.mobile_app_x"]
    assert new_options["near_done_offset"] == 7  # user value kept
    assert new_options["pit_deviation"] == const.DEFAULT_PIT_DEVIATION  # default added


def test_current_entry_unchanged_and_newer_refused():
    mig, _ = _load()
    data, options = {"model": "isc027bw"}, {"alert_kinds": ["done"]}
    assert mig.migrate(mig.CONFIG_VERSION, mig.CONFIG_MINOR_VERSION, data, options) == (
        data,
        options,
        mig.CONFIG_VERSION,
        mig.CONFIG_MINOR_VERSION,
    )
    assert mig.migrate(mig.CONFIG_VERSION + 1, 0, data, options) is None
