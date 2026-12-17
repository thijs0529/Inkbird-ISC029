"""Config flow for Inkbird smoker controllers (ISC-007BW, ISC-027BW, ISC-028BW, ISC-029BW).

Setup paths:
1. Bluetooth discovery: Home Assistant finds the controller on its own and the
   model is recognised from its Bluetooth name.
2. Add manually: pick the model (and, if found, the Bluetooth device).
Models with Wi-Fi then offer:
   a. Tuya cloud login: finds the controller, fetches the local key and
      locates it on your LAN automatically.
   b. Manual: IP, device ID and local key.
   c. Bluetooth only.
Bluetooth-only models go straight on.

Every path ends with choosing where alerts are sent.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    AreaSelector,
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    QrCodeSelector,
    QrCodeSelectorConfig,
    QrErrorCorrectionLevel,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.storage import Store

from .const import (
    ALERT_KINDS,
    CONF_AREA_ID,
    CONF_BLE_ADDRESS,
    CONF_DEVICE_ID,
    CONF_LOCAL_KEY,
    CONF_MODEL,
    CONF_PROTOCOL_VERSION,
    CONF_TUYA_ACCESS_ID,
    CONF_TUYA_ACCESS_SECRET,
    CONF_TUYA_REGION,
    CONF_USER_CODE,
    DEFAULT_NEAR_DONE_OFFSET,
    DEFAULT_OFFLINE_MINUTES,
    DEFAULT_PIT_DEVIATION,
    DEFAULT_PIT_DEVIATION_MINUTES,
    DEFAULT_PRESETS,
    DEFAULT_PROTOCOL_VERSION,
    DOMAIN,
    OPT_ALERT_KINDS,
    OPT_LIVE_ACTIVITY_TARGET,
    OPT_NEAR_DONE_OFFSET,
    OPT_NOTIFY_TARGETS,
    OPT_OFFLINE_MINUTES,
    OPT_PIT_DEVIATION,
    OPT_PIT_DEVIATION_MINUTES,
    OPT_PRESETS,
    OPT_REPEAT_DONE,
    PROTOCOL_VERSIONS,
    TUYA_REGIONS,
)
from .messages import model_label, text
from .migrations import CONFIG_MINOR_VERSION, CONFIG_VERSION
from .models import (
    DEFAULT_MODEL,
    MODELS,
    get_model,
    model_from_ble_name,
    model_from_tuya_name,
    model_from_tuya_product,
)
from .presets import parse_presets
from .tuya import (
    QR_PREFIX,
    CloudDevice,
    cloud_find_devices,
    lan_find_device,
    lan_scan_subnets,
    qr_finish,
    qr_start,
    test_connection,
)

_LOGGER = logging.getLogger(__name__)

_SKIP_NOTIFY = {"send_message", "persistent_notification", "notify"}
_NO_LIVE = "none"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _mobile_app_names(hass: HomeAssistant) -> dict[str, str]:
    """notify.mobile_app_<slug> service -> phone name ("iPhone van Thijs")."""
    names: dict[str, str] = {}
    ent_reg = er.async_get(hass)
    for state in hass.states.async_all("notify"):
        entry = ent_reg.async_get(state.entity_id)
        if entry is not None and entry.platform == "mobile_app":
            names[state.entity_id.split(".", 1)[1]] = state.name
    return names


def _phone_label(service: str, names: dict[str, str]) -> str:
    slug = service.removeprefix("mobile_app_")
    return names.get(slug) or slug.replace("_", " ")


def _notify_choices(hass: HomeAssistant) -> list[SelectOptionDict]:
    """Every place Home Assistant can send a notification to."""
    names = _mobile_app_names(hass)
    phones: list[SelectOptionDict] = []
    others: list[SelectOptionDict] = []
    for service in sorted(hass.services.async_services_for_domain("notify")):
        if service in _SKIP_NOTIFY:
            continue
        if service.startswith("mobile_app_"):
            label = f"📱 {_phone_label(service, names)}"
            phones.append(SelectOptionDict(value=f"notify.{service}", label=label))
        else:
            others.append(SelectOptionDict(value=f"notify.{service}", label=f"🔔 {service}"))
    ent_reg = er.async_get(hass)
    for state in sorted(hass.states.async_all("notify"), key=lambda s: s.name):
        entry = ent_reg.async_get(state.entity_id)
        if entry is not None and entry.platform == "mobile_app":
            continue  # already listed as a phone (supports critical alerts)
        others.append(SelectOptionDict(value=state.entity_id, label=f"🔔 {state.name}"))
    return phones + others


def _live_choices(hass: HomeAssistant) -> list[SelectOptionDict]:
    names = _mobile_app_names(hass)
    choices = [SelectOptionDict(value=_NO_LIVE, label="—")]
    for service in sorted(hass.services.async_services_for_domain("notify")):
        if service.startswith("mobile_app_"):
            choices.append(
                SelectOptionDict(
                    value=f"notify.{service}", label=f"📱 {_phone_label(service, names)}"
                )
            )
    return choices


def _alerts_schema(hass: HomeAssistant, current: dict[str, Any]) -> vol.Schema:
    targets = _notify_choices(hass)
    default_targets = current.get(OPT_NOTIFY_TARGETS)
    if default_targets is None:
        default_targets = [
            c["value"] for c in targets if c["value"].startswith("notify.mobile_app_")
        ]
    live = current.get(OPT_LIVE_ACTIVITY_TARGET) or _NO_LIVE
    return vol.Schema(
        {
            vol.Optional(OPT_NOTIFY_TARGETS, default=default_targets): SelectSelector(
                SelectSelectorConfig(options=targets, multiple=True, mode=SelectSelectorMode.LIST)
            ),
            vol.Required(OPT_LIVE_ACTIVITY_TARGET, default=live): SelectSelector(
                SelectSelectorConfig(options=_live_choices(hass), mode=SelectSelectorMode.DROPDOWN)
            ),
            vol.Required(
                OPT_REPEAT_DONE, default=current.get(OPT_REPEAT_DONE, True)
            ): BooleanSelector(),
        }
    )


def _alert_kinds_schema(current: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(
                OPT_ALERT_KINDS, default=list(current.get(OPT_ALERT_KINDS, ALERT_KINDS))
            ): SelectSelector(
                SelectSelectorConfig(
                    options=ALERT_KINDS,
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                    translation_key="alert_kinds",
                )
            ),
        }
    )


def _clean_alert_input(user_input: dict[str, Any]) -> dict[str, Any]:
    out = dict(user_input)
    if out.get(OPT_LIVE_ACTIVITY_TARGET) == _NO_LIVE:
        out[OPT_LIVE_ACTIVITY_TARGET] = None
    return out


# ---------------------------------------------------------------------------
# config flow
# ---------------------------------------------------------------------------
class InkbirdConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = CONFIG_VERSION
    MINOR_VERSION = CONFIG_MINOR_VERSION

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._cloud_devices: list[CloudDevice] = []
        self._title = "Inkbird"
        self._options: dict[str, Any] = {}
        self._area_asked = False

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return InkbirdOptionsFlow()

    # --- entry points -------------------------------------------------------
    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        model = model_from_ble_name(discovery_info.name)
        if model is None:
            return self.async_abort(reason="not_supported")
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        if self._address_in_use(discovery_info.address):
            return self.async_abort(reason="already_configured")
        self._data[CONF_BLE_ADDRESS] = discovery_info.address
        self._data[CONF_MODEL] = model.key
        self._title = f"Inkbird {model.name}"
        self.context["title_placeholders"] = {"name": f"{model.name} ({discovery_info.name})"}
        return await self.async_step_bluetooth_confirm()

    def _address_in_use(self, address: str) -> bool:
        """Already set up under another unique ID, e.g. a replacement controller."""
        address = address.upper()
        for entry in self._async_current_entries(include_ignore=False):
            if (entry.data.get(CONF_BLE_ADDRESS) or "").upper() == address:
                return True
            coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
            if coordinator is not None and (coordinator.ble_address or "").upper() == address:
                return True
        return False

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        model = get_model(self._data.get(CONF_MODEL))
        if user_input is None:
            return self.async_show_form(
                step_id="bluetooth_confirm",
                description_placeholders={
                    "model": model.name,
                    "note": model_label(self.hass.config.language, model),
                },
            )
        return await self.async_step_connection()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Add manually: choose the model and, if seen, its Bluetooth device."""
        seen = self._seen_controllers()
        if user_input is not None:
            model = get_model(user_input[CONF_MODEL])
            self._data[CONF_MODEL] = model.key
            self._title = f"Inkbird {model.name}"
            address = user_input.get(CONF_BLE_ADDRESS)
            if address and address != "auto":
                self._data[CONF_BLE_ADDRESS] = address
            return await self.async_step_connection()
        default_model = next(iter(seen.values()))[1] if seen else DEFAULT_MODEL
        lang = self.hass.config.language
        models = [
            SelectOptionDict(value=m.key, label=model_label(lang, m)) for m in MODELS.values()
        ]
        schema: dict[Any, Any] = {
            vol.Required(CONF_MODEL, default=default_model): SelectSelector(
                SelectSelectorConfig(options=models, mode=SelectSelectorMode.LIST)
            )
        }
        if seen:  # only when a controller is actually in Bluetooth range
            devices = [
                SelectOptionDict(value=addr, label=f"{name} ({addr})")
                for addr, (name, _key) in seen.items()
            ] + [SelectOptionDict(value="auto", label=text(lang, "ble_auto"))]
            schema[vol.Optional(CONF_BLE_ADDRESS, default=devices[0]["value"])] = SelectSelector(
                SelectSelectorConfig(options=devices, mode=SelectSelectorMode.DROPDOWN)
            )
        return self.async_show_form(step_id="user", data_schema=vol.Schema(schema))

    def _seen_controllers(self) -> dict[str, tuple[str, str]]:
        """Inkbird controllers currently seen over Bluetooth: address -> (name, model key)."""
        out: dict[str, tuple[str, str]] = {}
        for info in async_discovered_service_info(self.hass, connectable=True):
            model = model_from_ble_name(info.name)
            if model is not None:
                out[info.address] = (info.name or model.name, model.key)
        return out

    async def async_step_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Models with Wi-Fi: cloud, manual or Bluetooth only. Others: Bluetooth only."""
        if not get_model(self._data.get(CONF_MODEL)).wifi:
            return await self.async_step_bluetooth_only()
        return self.async_show_menu(
            step_id="connection", menu_options=["qr", "cloud", "manual", "bluetooth_only"]
        )

    # --- Tuya cloud ---------------------------------------------------------
    # --- reauthentication / reconfiguration ----------------------------------
    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The local key stopped working, e.g. after re-pairing in the app."""
        self._data = dict(entry_data)
        return self.async_show_menu(step_id="reauth_confirm", menu_options=["qr", "manual"])

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """New controller, new IP or new local key: keeps all entities and settings."""
        self._data = dict(self._get_reconfigure_entry().data)
        if not get_model(self._data.get(CONF_MODEL)).wifi:
            return self.async_abort(reason="no_wifi_model")
        return self.async_show_menu(step_id="reconfigure", menu_options=["qr", "cloud", "manual"])

    # --- Smart Life app login (QR code) --------------------------------------
    async def async_step_qr(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the app's user code, then show a QR code to scan with the app."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._user_code = user_input[CONF_USER_CODE].strip()
            try:
                self._qr_token = await self.hass.async_add_executor_job(qr_start, self._user_code)
            except PermissionError:
                errors["base"] = "qr_user_code"
            except Exception:
                _LOGGER.exception("Tuya QR login error")
                errors["base"] = "cannot_connect"
            else:
                return await self.async_step_qr_scan()
        return self.async_show_form(
            step_id="qr",
            data_schema=vol.Schema(
                {vol.Required(CONF_USER_CODE, default=getattr(self, "_user_code", "")): str}
            ),
            errors=errors,
        )

    async def async_step_qr_scan(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                devices = await self.hass.async_add_executor_job(
                    qr_finish, self._qr_token, self._user_code
                )
            except Exception:
                _LOGGER.exception("Tuya QR login error")
                devices, errors["base"] = None, "cannot_connect"
            if devices is None:
                errors.setdefault("base", "qr_not_scanned")
                try:  # a fresh code, the old one may have expired
                    self._qr_token = await self.hass.async_add_executor_job(
                        qr_start, self._user_code
                    )
                except Exception:
                    _LOGGER.debug("Could not refresh the QR code", exc_info=True)
            elif not devices:
                errors["base"] = "no_devices_app"
            else:
                self._cloud_devices = devices
                if len(devices) == 1:
                    return await self._use_cloud_device(devices[0])
                return await self.async_step_pick()
        return self.async_show_form(
            step_id="qr_scan",
            data_schema=vol.Schema(
                {
                    vol.Optional("qr_code"): QrCodeSelector(
                        QrCodeSelectorConfig(
                            data=f"{QR_PREFIX}{self._qr_token}",
                            scale=5,
                            error_correction_level=QrErrorCorrectionLevel.QUARTILE,
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_cloud(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                devices = await self.hass.async_add_executor_job(
                    cloud_find_devices,
                    user_input[CONF_TUYA_REGION],
                    user_input[CONF_TUYA_ACCESS_ID].strip(),
                    user_input[CONF_TUYA_ACCESS_SECRET].strip(),
                )
            except PermissionError:
                errors["base"] = "cloud_auth"
            except Exception:
                _LOGGER.exception("Tuya cloud error")
                errors["base"] = "cannot_connect"
            else:
                if not devices:
                    errors["base"] = "no_devices"
                else:
                    self._cloud_devices = devices
                    if len(devices) == 1:
                        return await self._use_cloud_device(devices[0])
                    return await self.async_step_pick()
        return self.async_show_form(
            step_id="cloud",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_TUYA_REGION, default="eu"): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=k, label=v) for k, v in TUYA_REGIONS.items()
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Required(CONF_TUYA_ACCESS_ID): str,
                    vol.Required(CONF_TUYA_ACCESS_SECRET): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            dev = next(d for d in self._cloud_devices if d.device_id == user_input[CONF_DEVICE_ID])
            return await self._use_cloud_device(dev)
        inkbird = [d for d in self._cloud_devices if self._is_inkbird(d)]
        others = [d for d in self._cloud_devices if not self._is_inkbird(d)]
        if len(inkbird) == 1:
            return await self._use_cloud_device(inkbird[0])
        options = [
            SelectOptionDict(value=d.device_id, label=f"🔥 {d.name} ({d.device_id})")
            for d in inkbird
        ] + [SelectOptionDict(value=d.device_id, label=f"{d.name} ({d.device_id})") for d in others]
        return self.async_show_form(
            step_id="pick" if inkbird else "pick_none",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DEVICE_ID): SelectSelector(
                        SelectSelectorConfig(options=options)
                    )
                }
            ),
        )

    async def async_step_pick_none(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """No Inkbird among the account's devices: same list, with a warning."""
        return await self.async_step_pick(user_input)

    @staticmethod
    def _is_inkbird(dev: CloudDevice) -> bool:
        return bool(
            model_from_tuya_product(dev.product_id)
            or model_from_tuya_name(dev.name, dev.product_name)
        )

    async def _use_cloud_device(self, dev: CloudDevice) -> ConfigFlowResult:
        self._data[CONF_DEVICE_ID] = dev.device_id
        self._data[CONF_LOCAL_KEY] = dev.local_key
        model = model_from_tuya_product(dev.product_id) or model_from_tuya_name(
            dev.name, dev.product_name
        )
        if CONF_MODEL not in self._data and model:
            self._data[CONF_MODEL] = model.key
        self._title = f"Inkbird {get_model(self._data.get(CONF_MODEL)).name}"
        found = await self.hass.async_add_executor_job(lan_find_device, dev.device_id)
        if found is None:
            # No broadcast seen (common while the app is connected): try every address
            # on Home Assistant's own network that has the Tuya port open.
            subnets = await self._local_subnets()
            found = await self.hass.async_add_executor_job(
                lan_scan_subnets, dev.device_id, dev.local_key, subnets
            )
        if found is None:
            # Not found (different subnet / VLAN): ask for the IP address
            return await self.async_step_manual()
        host, version = found
        status = await self.hass.async_add_executor_job(
            test_connection, dev.device_id, host, dev.local_key, version
        )
        if "dps" not in status:
            return await self.async_step_manual()
        self._data[CONF_HOST] = host
        self._data[CONF_PROTOCOL_VERSION] = version
        return await self._finish_device()

    async def _local_subnets(self) -> list[str]:
        """IPv4 networks of Home Assistant's own adapters (max /24 each)."""
        from homeassistant.components import network

        nets: list[str] = []
        try:
            adapters = await network.async_get_adapters(self.hass)
        except Exception:
            return nets
        for adapter in adapters:
            if not adapter.get("enabled"):
                continue
            for ip in adapter.get("ipv4", []):
                prefix = max(int(ip.get("network_prefix", 24)), 24)
                nets.append(f"{ip['address']}/{prefix}")
        return nets

    # --- manual -------------------------------------------------------------
    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = {k: v.strip() if isinstance(v, str) else v for k, v in user_input.items()}
            status = await self.hass.async_add_executor_job(
                test_connection,
                user_input[CONF_DEVICE_ID],
                user_input[CONF_HOST],
                user_input[CONF_LOCAL_KEY],
                user_input[CONF_PROTOCOL_VERSION],
            )
            if "dps" in status:
                self._data.update(user_input)
                return await self._finish_device()
            errors["base"] = "invalid_auth" if str(status.get("Err")) == "914" else "cannot_connect"
        defaults = {**self._data, **(user_input or {})}
        return self.async_show_form(
            step_id="manual",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
                    vol.Required(CONF_DEVICE_ID, default=defaults.get(CONF_DEVICE_ID, "")): str,
                    vol.Required(
                        CONF_LOCAL_KEY, default=defaults.get(CONF_LOCAL_KEY, "")
                    ): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                    vol.Required(
                        CONF_PROTOCOL_VERSION,
                        default=defaults.get(CONF_PROTOCOL_VERSION, DEFAULT_PROTOCOL_VERSION),
                    ): vol.In(PROTOCOL_VERSIONS),
                }
            ),
            errors=errors,
        )

    # --- Bluetooth only -----------------------------------------------------
    async def async_step_bluetooth_only(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if self.unique_id is None:
            await self.async_set_unique_id(
                self._data.get(CONF_BLE_ADDRESS)
                or f"ble_{self._data.get(CONF_MODEL, DEFAULT_MODEL)}"
            )
            self._abort_if_unique_id_configured()
        return await self.async_step_alerts()

    async def _finish_device(self) -> ConfigFlowResult:
        if self.source in (SOURCE_REAUTH, SOURCE_RECONFIGURE):
            # same entry and unique_id, so all entities and history stay
            entry = (
                self._get_reauth_entry()
                if self.source == SOURCE_REAUTH
                else self._get_reconfigure_entry()
            )
            updates = {
                k: self._data[k]
                for k in (CONF_HOST, CONF_DEVICE_ID, CONF_LOCAL_KEY, CONF_PROTOCOL_VERSION)
                if k in self._data
            }
            new_controller = (
                CONF_DEVICE_ID in updates
                and entry.data.get(CONF_DEVICE_ID)
                and updates[CONF_DEVICE_ID] != entry.data[CONF_DEVICE_ID]
            )
            if not new_controller:
                return self.async_update_reload_and_abort(entry, data_updates=updates)
            # Another controller (e.g. a replacement): same entities and history, but find
            # its Bluetooth by name again and forget the old unit's settings.
            await Store(self.hass, 1, f"{DOMAIN}.{entry.entry_id}.settings").async_remove()
            data = {k: v for k, v in {**entry.data, **updates}.items() if k != CONF_BLE_ADDRESS}
            return self.async_update_reload_and_abort(entry, data=data)
        if self.unique_id is None:
            await self.async_set_unique_id(self._data[CONF_DEVICE_ID])
            self._abort_if_unique_id_configured(updates={CONF_HOST: self._data.get(CONF_HOST)})
        return await self.async_step_alerts()

    # --- where do alerts go -------------------------------------------------
    async def async_step_area(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Where the controller is. Set before the entities exist, so their IDs get the area."""
        if user_input is not None:
            self._area_asked = True
            if area := user_input.get(CONF_AREA_ID):
                self._data[CONF_AREA_ID] = area
            return await self.async_step_alerts()
        return self.async_show_form(
            step_id="area",
            data_schema=vol.Schema({vol.Optional(CONF_AREA_ID): AreaSelector()}),
        )

    async def async_step_alerts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None and not self._area_asked:
            return await self.async_step_area()
        if user_input is not None:
            options = {
                **_clean_alert_input(user_input),
                OPT_PRESETS: DEFAULT_PRESETS,
                OPT_NEAR_DONE_OFFSET: DEFAULT_NEAR_DONE_OFFSET,
                OPT_PIT_DEVIATION: DEFAULT_PIT_DEVIATION,
                OPT_PIT_DEVIATION_MINUTES: DEFAULT_PIT_DEVIATION_MINUTES,
                OPT_OFFLINE_MINUTES: DEFAULT_OFFLINE_MINUTES,
            }
            self._options = options
            return await self.async_step_alert_types()
        return self.async_show_form(step_id="alerts", data_schema=_alerts_schema(self.hass, {}))

    async def async_step_alert_types(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Which alerts are sent (separate from where they go)."""
        if user_input is not None:
            options = {**self._options, OPT_ALERT_KINDS: user_input.get(OPT_ALERT_KINDS, [])}
            self._data.setdefault(CONF_MODEL, DEFAULT_MODEL)
            return self.async_create_entry(title=self._title, data=self._data, options=options)
        return self.async_show_form(step_id="alert_types", data_schema=_alert_kinds_schema({}))


# ---------------------------------------------------------------------------
# options flow
# ---------------------------------------------------------------------------
class InkbirdOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init", menu_options=["alerts", "alert_types", "thresholds", "presets"]
        )

    def _save(self, changes: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    async def async_step_alerts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(_clean_alert_input(user_input))
        return self.async_show_form(
            step_id="alerts", data_schema=_alerts_schema(self.hass, dict(self.config_entry.options))
        )

    async def async_step_alert_types(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self._save({OPT_ALERT_KINDS: user_input.get(OPT_ALERT_KINDS, [])})
        return self.async_show_form(
            step_id="alert_types", data_schema=_alert_kinds_schema(dict(self.config_entry.options))
        )

    async def async_step_thresholds(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        o = self.config_entry.options

        def num(lo: float, hi: float, unit: str) -> NumberSelector:
            return NumberSelector(
                NumberSelectorConfig(
                    min=lo, max=hi, step=1, unit_of_measurement=unit, mode=NumberSelectorMode.BOX
                )
            )

        return self.async_show_form(
            step_id="thresholds",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        OPT_NEAR_DONE_OFFSET,
                        default=o.get(OPT_NEAR_DONE_OFFSET, DEFAULT_NEAR_DONE_OFFSET),
                    ): num(1, 20, "°C"),
                    vol.Required(
                        OPT_PIT_DEVIATION, default=o.get(OPT_PIT_DEVIATION, DEFAULT_PIT_DEVIATION)
                    ): num(5, 50, "°C"),
                    vol.Required(
                        OPT_PIT_DEVIATION_MINUTES,
                        default=o.get(OPT_PIT_DEVIATION_MINUTES, DEFAULT_PIT_DEVIATION_MINUTES),
                    ): num(1, 30, "min"),
                    vol.Required(
                        OPT_OFFLINE_MINUTES,
                        default=o.get(OPT_OFFLINE_MINUTES, DEFAULT_OFFLINE_MINUTES),
                    ): num(1, 30, "min"),
                }
            ),
        )

    async def async_step_presets(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if parse_presets(user_input[OPT_PRESETS]):
                return self._save(user_input)
            errors["base"] = "no_presets"
        return self.async_show_form(
            step_id="presets",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        OPT_PRESETS,
                        default=self.config_entry.options.get(OPT_PRESETS, DEFAULT_PRESETS),
                    ): TextSelector(TextSelectorConfig(multiline=True))
                }
            ),
            errors=errors,
        )
