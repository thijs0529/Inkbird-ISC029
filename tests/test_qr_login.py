"""Smart Life QR login: picks the Inkbird controllers from the app account."""

import importlib.util
import pathlib
import sys
import types

import pytest

PKG = pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "inkbird_smoker"


@pytest.fixture
def tuya(monkeypatch):
    monkeypatch.setitem(sys.modules, "tinytuya", types.ModuleType("tinytuya"))
    sharing = types.ModuleType("tuya_sharing")
    calls = {}

    class LoginControl:
        def qr_code(self, client_id, schema, user_code):
            calls["qr"] = (client_id, schema, user_code)
            if user_code == "bad":
                return {"success": False, "msg": "invalid user code"}
            return {"success": True, "result": {"qrcode": "TOKEN"}}

        def login_result(self, token, client_id, user_code):
            if token != "SCANNED":
                return False, {"success": False}
            return True, {
                "t": 1,
                "uid": "u",
                "expire_time": 7200,
                "access_token": "a",
                "refresh_token": "r",
                "terminal_id": "term",
                "endpoint": "https://x",
            }

    class Dev:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    class Manager:
        def __init__(self, client_id, user_code, terminal_id, end_point, token_response=None):
            calls["manager"] = (terminal_id, end_point, sorted(token_response))
            self.device_map = {}

        def update_device_cache(self):
            self.device_map = {
                "a": Dev(
                    id="a",
                    name="ISC-029-BW",
                    local_key="k1",
                    category="mzj",
                    product_name="ISC-029-BW",
                ),
                "b": Dev(id="b", name="Lamp", local_key="k2", category="dj", product_name="Bulb"),
            }

    sharing.LoginControl, sharing.Manager = LoginControl, Manager
    monkeypatch.setitem(sys.modules, "tuya_sharing", sharing)
    pkg = types.ModuleType("qrpkg")
    pkg.__path__ = [str(PKG)]
    monkeypatch.setitem(sys.modules, "qrpkg", pkg)
    for name in ("const", "tuya"):
        spec = importlib.util.spec_from_file_location(f"qrpkg.{name}", PKG / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, f"qrpkg.{name}", mod)
        spec.loader.exec_module(mod)
    return mod, calls


def test_qr_flow(tuya):
    mod, calls = tuya
    assert mod.qr_start("ABC123") == "TOKEN"
    assert calls["qr"] == ("HA_3y9q4ak7g4ephrvke", "haauthorize", "ABC123")
    assert mod.qr_finish("TOKEN", "ABC123") is None  # not scanned yet
    devices = mod.qr_finish("SCANNED", "ABC123")
    assert [(d.device_id, d.local_key) for d in devices] == [("a", "k1")]  # lamp skipped
    assert calls["manager"] == (
        "term",
        "https://x",
        ["access_token", "expire_time", "refresh_token", "t", "uid"],
    )


def test_qr_bad_user_code(tuya):
    mod, _ = tuya
    with pytest.raises(PermissionError):
        mod.qr_start("bad")


def test_wrong_local_key_triggers_reauth_once(tuya):
    mod, _ = tuya
    calls = []
    link = mod.TuyaLink(
        "id",
        "1.2.3.4",
        "key",
        "3.5",
        on_dps=lambda d: None,
        on_available=lambda a: None,
        on_auth_failure=lambda: calls.append(1),
    )
    for _ in range(5):
        assert link._handle({"Err": "914", "Error": "Check device key or version"}) is False
    assert calls == [1]  # after 3 failures, only once
    link._handle({"dps": {"101": "x"}})  # works again: counter reset
    assert link._key_errors == 0
