"""Tuya LAN link (persistent, in a worker thread) and setup helpers.

The ISC-029BW is a Tuya device. Locally it speaks the Tuya protocol (3.5) on
TCP 6668. The local key comes from the Tuya cloud once, during setup.
"""

from __future__ import annotations

import contextlib
import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import tinytuya

from .const import DP_ALL, HEARTBEAT_INTERVAL, RECONNECT_DELAY, REFRESH_INTERVAL

_LOGGER = logging.getLogger(__name__)

# tinytuya error codes that mean the link is gone and we should reconnect
_FATAL_ERRORS = {"900", "901", "905", "914"}


# ---------------------------------------------------------------------------
# Setup helpers (blocking, run in an executor)
# ---------------------------------------------------------------------------
@dataclass
class CloudDevice:
    device_id: str
    name: str
    local_key: str
    product_name: str
    product_id: str = ""


def cloud_find_devices(region: str, access_id: str, access_secret: str) -> list[CloudDevice]:
    """Log in to a Tuya IoT project and return the Inkbird smoker controllers in it."""
    cloud = tinytuya.Cloud(apiRegion=region, apiKey=access_id, apiSecret=access_secret)
    if getattr(cloud, "error", None):
        raise PermissionError(str(cloud.error))
    devices = cloud.getdevices(verbose=False)
    if not isinstance(devices, list):
        raise PermissionError(str(devices))
    found = []
    for dev in devices:
        if _is_inkbird(
            dev.get("category"), dev.get("name"), dev.get("product_name"), dev.get("product_id")
        ):
            found.append(
                CloudDevice(
                    device_id=dev["id"],
                    name=dev.get("name") or "Inkbird",
                    local_key=dev.get("key", ""),
                    product_name=dev.get("product_name", ""),
                    product_id=dev.get("product_id", ""),
                )
            )
    return found


# Smart Life / Tuya Smart app login by QR code (same app registration as Home
# Assistant's own Tuya integration): no Tuya IoT developer project needed.
QR_CLIENT_ID = "HA_3y9q4ak7g4ephrvke"
QR_SCHEMA = "haauthorize"
QR_PREFIX = "tuyaSmart--qrLogin?token="


def _is_inkbird(
    category: str | None, name: str | None, product: str | None, product_id: str | None = None
) -> bool:
    from .models import model_from_tuya_product

    text = f"{name or ''} {product or ''}".lower()
    return (
        category == "mzj"
        or "isc" in text
        or "inkbird" in text
        or model_from_tuya_product(product_id) is not None
    )


def qr_start(user_code: str) -> str:
    """Ask Tuya for a login QR code for this app user code; returns the token."""
    from tuya_sharing import LoginControl

    response = LoginControl().qr_code(QR_CLIENT_ID, QR_SCHEMA, user_code)
    if not response.get("success"):
        raise PermissionError(str(response.get("msg") or response.get("code") or response))
    return response["result"]["qrcode"]


def qr_finish(token: str, user_code: str) -> list[CloudDevice] | None:
    """After the QR code is scanned: the Inkbird smoker controllers in the app account.

    None = not scanned / not confirmed yet. Nothing is stored: the login is only
    used to read the device ID and local key.
    """
    from tuya_sharing import LoginControl, Manager

    ok, info = LoginControl().login_result(token, QR_CLIENT_ID, user_code)
    if not ok:
        return None
    manager = Manager(
        QR_CLIENT_ID,
        user_code,
        info["terminal_id"],
        info["endpoint"],
        {k: info.get(k) for k in ("t", "uid", "expire_time", "access_token", "refresh_token")},
    )
    manager.update_device_cache()
    devices, inkbirds = [], []
    for dev in manager.device_map.values():
        if not getattr(dev, "local_key", None):
            continue  # sub-devices / devices without a local key
        found = CloudDevice(
            device_id=dev.id,
            name=dev.name or "Inkbird",
            local_key=dev.local_key,
            product_name=dev.product_name or "",
            product_id=getattr(dev, "product_id", "") or "",
        )
        devices.append(found)
        if _is_inkbird(dev.category, found.name, found.product_name, found.product_id):
            inkbirds.append(found)
    # Renamed in the app ("BBQ smoker")? Then let the user pick from all devices.
    return inkbirds or devices


def lan_scan_subnets(device_id: str, local_key: str, subnets: list[str]) -> tuple[str, str] | None:
    """Find the controller by trying the Tuya port (6668) on every address of the subnets.

    Used when no UDP broadcast was seen. Returns (ip, version) of the address that
    answers with this device ID and local key.
    """
    import ipaddress
    import socket
    from concurrent.futures import ThreadPoolExecutor

    hosts: list[str] = []
    for net in subnets:
        try:
            hosts += [str(h) for h in ipaddress.ip_network(net, strict=False).hosts()]
        except ValueError:
            continue

    def port_open(host: str) -> str | None:
        try:
            with socket.create_connection((host, 6668), timeout=0.5):
                return host
        except OSError:
            return None

    with ThreadPoolExecutor(max_workers=64) as pool:
        candidates = [h for h in pool.map(port_open, dict.fromkeys(hosts)) if h]
    for host in candidates[:20]:
        for version in ("3.5", "3.4", "3.3"):
            if "dps" in test_connection(device_id, host, local_key, version):
                return host, version
    return None


def lan_find_device(device_id: str) -> tuple[str, str] | None:
    """Listen for Tuya UDP broadcasts (~20 s) and return (ip, version) for the device."""
    try:
        found = tinytuya.deviceScan(verbose=False)
    except Exception:
        _LOGGER.debug("LAN scan failed", exc_info=True)
        return None
    for addr, info in found.items():
        if device_id in (info.get("gwId"), info.get("id")):
            return info.get("ip", addr), str(info.get("version") or "3.5")
    return None


def test_connection(device_id: str, host: str, local_key: str, version: str) -> dict[str, Any]:
    dev = tinytuya.Device(device_id, host, local_key, version=float(version))
    dev.set_socketTimeout(5)
    try:
        return dev.status() or {}
    finally:
        dev.close()


# ---------------------------------------------------------------------------
# Persistent link
# ---------------------------------------------------------------------------
class TuyaLink:
    """Keeps a persistent socket open and forwards DP updates to callbacks."""

    def __init__(
        self,
        device_id: str,
        host: str,
        local_key: str,
        version: str,
        on_dps: Callable[[dict[str, Any]], None],
        on_available: Callable[[bool], None],
        dp_list: list[int] | None = None,
        on_auth_failure: Callable[[], None] | None = None,
    ) -> None:
        self._on_auth_failure = on_auth_failure
        self._key_errors = 0
        self._dp_list = dp_list or [int(dp) for dp in DP_ALL]
        self._device_id = device_id
        self._host = host
        self._local_key = local_key
        self._version = float(version)
        self._on_dps = on_dps
        self._on_available = on_available
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._dev: tinytuya.Device | None = None
        self._available = False
        self._commands: queue.SimpleQueue[dict[str, Any]] = queue.SimpleQueue()

    @property
    def available(self) -> bool:
        return self._available

    def send_dps(self, dps: dict[str, Any]) -> None:
        self._commands.put(dps)

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, name=f"inkbird_smoker_{self._device_id}", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if (dev := self._dev) is not None:
            with contextlib.suppress(Exception):
                dev.close()
        if self._thread:
            self._thread.join(timeout=10)

    # ------------------------------------------------------------------
    def _set_available(self, value: bool) -> None:
        if value != self._available:
            self._available = value
            self._on_available(value)

    def _handle(self, data: Any) -> bool:
        if not isinstance(data, dict):
            return True
        if "Err" in data:
            if str(data.get("Err")) in _FATAL_ERRORS:
                _LOGGER.debug("Tuya link error: %s", data)
                if str(data.get("Err")) == "914":  # wrong local key / version
                    self._key_errors += 1
                    if self._key_errors == 3 and self._on_auth_failure:
                        self._on_auth_failure()
                return False
            return True
        if dps := data.get("dps"):
            self._key_errors = 0
            self._set_available(True)
            self._on_dps({str(k): v for k, v in dps.items()})
        return True

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self._session()
            except Exception:
                _LOGGER.exception("Unexpected error in Tuya link")
            finally:
                if self._dev is not None:
                    with contextlib.suppress(Exception):
                        self._dev.close()
                    self._dev = None
            self._set_available(False)
            self._stop.wait(RECONNECT_DELAY)

    def _session(self) -> None:
        dev = tinytuya.Device(self._device_id, self._host, self._local_key, version=self._version)
        dev.set_socketPersistent(True)
        dev.set_socketTimeout(1)
        self._dev = dev
        if not self._handle(dev.status()):
            return
        self._request_refresh(dev)
        last_beat = last_refresh = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            if now - last_beat >= HEARTBEAT_INTERVAL:
                dev.heartbeat(nowait=True)
                last_beat = now
            if now - last_refresh >= REFRESH_INTERVAL:
                if not self._handle(dev.status()):
                    return
                self._request_refresh(dev)
                last_refresh = now
            while not self._commands.empty():
                for dp, value in self._commands.get_nowait().items():
                    dev.set_value(int(dp), value, nowait=True)
            if not self._handle(dev.receive()):
                return

    def _request_refresh(self, dev: tinytuya.Device) -> None:
        try:
            dev.updatedps(self._dp_list, nowait=True)
        except Exception:
            _LOGGER.debug("updatedps not supported", exc_info=True)
