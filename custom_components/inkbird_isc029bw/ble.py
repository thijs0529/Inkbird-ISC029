"""Bluetooth link to the ISC-029BW via Home Assistant's Bluetooth stack.

Connects automatically whenever the controller is seen by a local adapter or
an ESPHome Bluetooth proxy, and drops back to Wi-Fi when the link is lost.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    establish_connection,
)

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback

from .const import (
    BLE_CHAR_LIVE,
    BLE_CHAR_SETTINGS,
    BLE_LOCAL_NAME,
    BLE_RETRY_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


class InkbirdBle:
    """Maintains an optional BLE connection and forwards raw frames."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        on_live: Callable[[bytes], None],
        on_settings: Callable[[bytes], None],
        on_connected: Callable[[bool], None],
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._on_live = on_live
        self._on_settings = on_settings
        self._on_connected = on_connected
        self._client: BleakClientWithServiceCache | None = None
        self._connecting = False
        self._last_attempt = 0.0
        self._unsub: CALLBACK_TYPE | None = None
        self._stopping = False
        self.address: str | None = None

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    @callback
    def start(self) -> None:
        self._unsub = bluetooth.async_register_callback(
            self._hass,
            self._seen,
            bluetooth.BluetoothCallbackMatcher(local_name=BLE_LOCAL_NAME, connectable=True),
            bluetooth.BluetoothScanningMode.ACTIVE,
        )
        # Device may already be in the cache
        for info in bluetooth.async_discovered_service_info(self._hass, connectable=True):
            if info.name == BLE_LOCAL_NAME:
                self._seen(info, bluetooth.BluetoothChange.ADVERTISEMENT)
                break

    async def async_stop(self) -> None:
        self._stopping = True
        if self._unsub:
            self._unsub()
            self._unsub = None
        client, self._client = self._client, None
        if client is not None:
            try:
                await client.disconnect()
            except BleakError:
                pass

    # ------------------------------------------------------------------
    @callback
    def _seen(
        self,
        info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        if self._stopping or self.connected or self._connecting:
            return
        if time.monotonic() - self._last_attempt < BLE_RETRY_INTERVAL:
            return
        self.address = info.address
        self._connecting = True
        self._last_attempt = time.monotonic()
        self._entry.async_create_background_task(
            self._hass, self._connect(info.device), "inkbird_isc029bw_ble_connect"
        )

    async def _connect(self, device: BLEDevice) -> None:
        client: BleakClientWithServiceCache | None = None
        try:
            # Use the freshest BLEDevice (could be via a different proxy)
            device = (
                bluetooth.async_ble_device_from_address(
                    self._hass, device.address, connectable=True
                )
                or device
            )
            client = await establish_connection(
                BleakClientWithServiceCache,
                device,
                BLE_LOCAL_NAME,
                disconnected_callback=self._disconnected,
                max_attempts=3,
            )
            await client.start_notify(BLE_CHAR_LIVE, self._live_notify)
            try:
                await client.start_notify(BLE_CHAR_SETTINGS, self._settings_notify)
            except BleakError:
                _LOGGER.debug("Settings notifications not available")
            # Notifications only come on change; read once for a baseline
            for char, handler in (
                (BLE_CHAR_LIVE, self._on_live),
                (BLE_CHAR_SETTINGS, self._on_settings),
            ):
                try:
                    handler(bytes(await client.read_gatt_char(char)))
                except BleakError:
                    _LOGGER.debug("Initial read of %s failed", char)
            if self._stopping:
                await client.disconnect()
                return
            self._client = client
            _LOGGER.info("Inkbird connected via Bluetooth (%s)", device.address)
            self._on_connected(True)
        except (BleakError, TimeoutError, OSError) as err:
            _LOGGER.debug("Inkbird Bluetooth connect failed: %s", err)
            if client is not None:
                try:
                    await client.disconnect()
                except BleakError:
                    pass
        finally:
            self._connecting = False

    @callback
    def _disconnected(self, _client: BleakClientWithServiceCache) -> None:
        if self._client is None:
            return
        self._client = None
        _LOGGER.info("Inkbird Bluetooth disconnected, using Wi-Fi")
        self._last_attempt = 0.0  # allow immediate reconnect on next advert
        self._on_connected(False)

    async def async_write_settings(self, frame: bytes) -> None:
        client = self._client
        if client is None or not client.is_connected:
            raise BleakError("not connected")
        await client.write_gatt_char(BLE_CHAR_SETTINGS, frame, response=False)

    def _live_notify(self, _sender, data: bytearray) -> None:
        self._on_live(bytes(data))

    def _settings_notify(self, _sender, data: bytearray) -> None:
        self._on_settings(bytes(data))
