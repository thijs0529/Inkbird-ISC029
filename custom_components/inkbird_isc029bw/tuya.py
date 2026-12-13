"""Tuya LAN link (persistent, in a worker thread) and setup helpers.

The ISC-029BW is a Tuya device. Locally it speaks the Tuya protocol (3.5) on
TCP 6668. The local key comes from the Tuya cloud once, during setup.
"""

from __future__ import annotations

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
        text = f"{dev.get('name', '')} {dev.get('product_name', '')}".lower()
        if dev.get("category") == "mzj" or "isc-029" in text or "isc029" in text:
            found.append(
                CloudDevice(
                    device_id=dev["id"],
                    name=dev.get("name") or "Inkbird ISC-029BW",
                    local_key=dev.get("key", ""),
                    product_name=dev.get("product_name", ""),
                )
            )
    return found


def lan_find_device(device_id: str) -> tuple[str, str] | None:
    """Listen for Tuya UDP broadcasts (~20 s) and return (ip, version) for the device."""
    try:
        found = tinytuya.deviceScan(verbose=False)
    except Exception:  # noqa: BLE001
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
    ) -> None:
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
            target=self._run, name=f"inkbird_isc029bw_{self._device_id}", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if (dev := self._dev) is not None:
            try:
                dev.close()
            except Exception:  # noqa: BLE001
                pass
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
                return False
            return True
        if dps := data.get("dps"):
            self._set_available(True)
            self._on_dps({str(k): v for k, v in dps.items()})
        return True

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self._session()
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error in Tuya link")
            finally:
                if self._dev is not None:
                    try:
                        self._dev.close()
                    except Exception:  # noqa: BLE001
                        pass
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

    @staticmethod
    def _request_refresh(dev: tinytuya.Device) -> None:
        try:
            dev.updatedps([int(dp) for dp in DP_ALL], nowait=True)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("updatedps not supported", exc_info=True)
