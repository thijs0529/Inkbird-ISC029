"""Bluetooth link via Home Assistant's Bluetooth stack, for every supported model.

Connects automatically whenever the controller is seen by a local adapter or
an ESPHome Bluetooth proxy (connectable / active). Which characteristics are
subscribed, read and polled depends on the model family.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback

from .const import BLE_RETRY_INTERVAL
from .models import FAMILY_FFF3, FAMILY_ISC007, FAMILY_TUYA_FRAMES, Model

_LOGGER = logging.getLogger(__name__)


def uuid(short: str) -> str:
    return f"0000{short.lower()}-0000-1000-8000-00805f9b34fb"


@dataclass(frozen=True)
class FamilyIo:
    notify: tuple[str, ...]           # subscribe (failures are tolerated)
    read: tuple[str, ...]             # read once after connecting
    poll: tuple[tuple[str, float], ...]  # (char, seconds) read periodically
    write_response: bool


FAMILY_IO: dict[str, FamilyIo] = {
    FAMILY_TUYA_FRAMES: FamilyIo(
        notify=("fff2", "fff5"), read=("fff2", "fff5"), poll=(), write_response=False
    ),
    FAMILY_FFF3: FamilyIo(
        notify=("fff2",),
        read=("fff1", "fff3", "fff2"),
        # FFF2 is polled too, in case the controller does not notify
        poll=(("fff2", 3.0), ("fff1", 15.0), ("fff3", 15.0)),
        write_response=True,
    ),
    FAMILY_ISC007: FamilyIo(
        notify=("fff6",), read=("fff1", "fff3"), poll=(("fff1", 60.0), ("fff3", 60.0)),
        write_response=True,
    ),
}


class InkbirdBle:
    """Maintains an optional BLE connection and forwards raw frames per characteristic."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        model: Model,
        address: str | None,
        on_frame: Callable[[str, bytes], None],
        on_connected: Callable[[bool], None],
    ) -> None:
        self._hass = hass
        self._entry = entry
        self._model = model
        self._io = FAMILY_IO[model.family]
        self._on_frame = on_frame
        self._on_connected = on_connected
        self._client: BleakClientWithServiceCache | None = None
        self._connecting = False
        self._last_attempt = 0.0
        self._unsubs: list[CALLBACK_TYPE] = []
        self._poll_task: asyncio.Task | None = None
        self._stopping = False
        self.address: str | None = address.upper() if address else None

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    # ------------------------------------------------------------------
    def _matches(self, info: bluetooth.BluetoothServiceInfoBleak) -> bool:
        if self.address:
            return info.address.upper() == self.address
        name = (info.name or "").upper()
        return any(name.startswith(p.upper()) for p in self._model.ble_names)

    @callback
    def start(self) -> None:
        if self.address:
            matchers = [bluetooth.BluetoothCallbackMatcher(address=self.address, connectable=True)]
        else:
            matchers = [
                bluetooth.BluetoothCallbackMatcher(local_name=f"{p}*", connectable=True)
                for p in self._model.ble_names
            ]
        for matcher in matchers:
            self._unsubs.append(
                bluetooth.async_register_callback(
                    self._hass, self._seen, matcher, bluetooth.BluetoothScanningMode.ACTIVE
                )
            )
        for info in bluetooth.async_discovered_service_info(self._hass, connectable=True):
            if self._matches(info):
                self._seen(info, bluetooth.BluetoothChange.ADVERTISEMENT)
                break

    async def async_stop(self) -> None:
        self._stopping = True
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._poll_task:
            self._poll_task.cancel()
            self._poll_task = None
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
        if self._stopping or self.connected or self._connecting or not self._matches(info):
            return
        if time.monotonic() - self._last_attempt < BLE_RETRY_INTERVAL:
            return
        self.address = info.address.upper()
        self._connecting = True
        self._last_attempt = time.monotonic()
        self._entry.async_create_background_task(
            self._hass, self._connect(info.device), "inkbird_isc029bw_ble_connect"
        )

    async def _connect(self, device: BLEDevice) -> None:
        client: BleakClientWithServiceCache | None = None
        try:
            device = (
                bluetooth.async_ble_device_from_address(self._hass, device.address, connectable=True)
                or device
            )
            client = await establish_connection(
                BleakClientWithServiceCache,
                device,
                self._model.name,
                disconnected_callback=self._disconnected,
                max_attempts=3,
            )
            for short in self._io.notify:
                try:
                    await client.start_notify(uuid(short), self._notify_handler(short))
                except BleakError:
                    _LOGGER.debug("Notifications on %s not available", short)
            for short in self._io.read:
                await self._read(client, short)
            if self._stopping:
                await client.disconnect()
                return
            self._client = client
            _LOGGER.info("%s connected via Bluetooth (%s)", self._model.name, device.address)
            self._on_connected(True)
            if self._io.poll:
                self._poll_task = self._entry.async_create_background_task(
                    self._hass, self._poll(client), "inkbird_isc029bw_ble_poll"
                )
        except (BleakError, TimeoutError, OSError) as err:
            _LOGGER.debug("%s Bluetooth connect failed: %s", self._model.name, err)
            if client is not None:
                try:
                    await client.disconnect()
                except BleakError:
                    pass
        finally:
            self._connecting = False

    async def _read(self, client: BleakClientWithServiceCache, short: str) -> bool:
        try:
            data = bytes(await asyncio.wait_for(client.read_gatt_char(uuid(short)), 8))
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("Read of %s failed: %s", short, err)
            return False
        self._on_frame(short, data)
        return True

    async def _poll(self, client: BleakClientWithServiceCache) -> None:
        last = {short: 0.0 for short, _ in self._io.poll}
        failures = 0
        while client.is_connected and not self._stopping:
            now = time.monotonic()
            for short, every in self._io.poll:
                if now - last[short] >= every:
                    last[short] = now
                    failures = 0 if await self._read(client, short) else failures + 1
            if failures >= 6:
                _LOGGER.debug("Repeated read failures, reconnecting")
                try:
                    await client.disconnect()
                except BleakError:
                    pass
                return
            await asyncio.sleep(1)

    def _notify_handler(self, short: str) -> Callable[[object, bytearray], None]:
        def handler(_sender: object, data: bytearray) -> None:
            self._on_frame(short, bytes(data))

        return handler

    @callback
    def _disconnected(self, _client: BleakClientWithServiceCache) -> None:
        if self._client is None:
            return
        self._client = None
        if self._poll_task:
            self._poll_task.cancel()
            self._poll_task = None
        _LOGGER.info("%s Bluetooth disconnected", self._model.name)
        self._last_attempt = 0.0  # allow immediate reconnect on next advert
        self._on_connected(False)

    async def async_write(self, short: str, frame: bytes) -> None:
        client = self._client
        if client is None or not client.is_connected:
            raise BleakError("not connected")
        await client.write_gatt_char(uuid(short), frame, response=self._io.write_response)
        # read back so the state reflects what the controller accepted
        if short in self._io.read:
            await self._read(client, short)
