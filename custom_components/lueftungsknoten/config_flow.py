"""Config Flow und Options Flow."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_MAC
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er, selector
import voluptuous as vol

from .const import (
    CONF_OUTDOOR_HUMIDITY,
    CONF_OUTDOOR_TEMPERATURE,
    CONF_PRESENCE,
    CONF_ROOM_HUMIDITY,
    CONF_ROOM_TEMPERATURE,
    DOMAIN,
    SETTINGS_FIRMWARE,
)
from .entries import house_entry, is_node_entry, loaded_hub
from .node import DEFAULT_ZONES, Node, area_name, discover_nodes, zone_label
from .node_config import (
    FORMS,
    SENSOR_MODES,
    SENSORS,
    TYPE_OPEN,
    TYPE_SINGLE,
    TYPE_TWIN,
    ConfigError,
    Setting,
    async_command,
    async_read_config,
    async_write_config,
    supports_setup,
)

PRESENCE_DOMAINS = [
    "light",
    "binary_sensor",
    "switch",
    "input_boolean",
    "person",
    "device_tracker",
    "media_player",
    "zone",
]
_PRESENCE_CLASSES = {"occupancy", "motion", "presence"}


def _sensor_selector(device_class: SensorDeviceClass) -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class=device_class))


def _outdoor_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(
                CONF_OUTDOOR_TEMPERATURE,
                description={"suggested_value": defaults.get(CONF_OUTDOOR_TEMPERATURE)},
            ): _sensor_selector(SensorDeviceClass.TEMPERATURE),
            vol.Optional(
                CONF_OUTDOOR_HUMIDITY,
                description={"suggested_value": defaults.get(CONF_OUTDOOR_HUMIDITY)},
            ): _sensor_selector(SensorDeviceClass.HUMIDITY),
        }
    )


def _device_of(hass: HomeAssistant, entity_id: str | None) -> str | None:
    if not entity_id:
        return None
    entry = er.async_get(hass).async_get(entity_id)
    return entry.device_id if entry else None


def _validate_pair(hass: HomeAssistant, temperature: str | None, humidity: str | None) -> str | None:
    """Fehlerschlüssel, wenn nur ein Wert oder zwei verschiedene Geräte gewählt sind."""
    if bool(temperature) != bool(humidity):
        return "pair_incomplete"
    dev_t, dev_h = _device_of(hass, temperature), _device_of(hass, humidity)
    if dev_t and dev_h and dev_t != dev_h:
        return "different_devices"
    return None


def suggest_room_sources(hass: HomeAssistant, node: Node) -> tuple[str | None, str | None]:
    """Vorschlag: Temperatur und Feuchte eines Geräts im Bereich des Knotens (nicht der Knoten selbst)."""
    if node.area_id is None:
        return None, None
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    by_device: dict[str, dict[str, str]] = {}
    for entry in ent_reg.entities.values():
        if entry.domain != "sensor" or entry.disabled_by or entry.device_id in {None, *node.device_ids}:
            continue
        area = entry.area_id
        if area is None and (device := dev_reg.async_get(entry.device_id)) is not None:
            area = device.area_id
        if area != node.area_id:
            continue
        device_class = entry.device_class or entry.original_device_class
        if device_class in (SensorDeviceClass.TEMPERATURE, SensorDeviceClass.HUMIDITY):
            by_device.setdefault(entry.device_id, {}).setdefault(str(device_class), entry.entity_id)
    for found in by_device.values():
        if "temperature" in found and "humidity" in found:
            return found["temperature"], found["humidity"]
    return None, None


def suggest_presence(hass: HomeAssistant, node: Node) -> list[str]:
    """Vorschlag: Bewegungs-/Präsenzmelder im Bereich, sonst die Lichter dort."""
    if node.area_id is None:
        return []
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    sensors: list[str] = []
    lights: list[str] = []
    for entry in ent_reg.entities.values():
        if entry.disabled_by or entry.hidden_by or entry.entity_category is not None:
            continue
        if entry.device_id in node.device_ids:
            continue
        area = entry.area_id
        if area is None and entry.device_id and (device := dev_reg.async_get(entry.device_id)):
            area = device.area_id
        if area != node.area_id:
            continue
        device_class = entry.device_class or entry.original_device_class
        if entry.domain == "binary_sensor" and device_class in _PRESENCE_CLASSES:
            sensors.append(entry.entity_id)
        elif entry.domain == "light":
            lights.append(entry.entity_id)
    return sorted(sensors) or sorted(lights)


MENU = ["outdoor", "zones", "done"]
NODE_MENU = [
    "node_settings",
    "identity",
    "calibration",
    "humidity",
    "window",
    "identify",
    "restart",
    "done",
]
OFFLINE_MENU = ["node_settings", "node_menu", "done"]
MAX_ADDRESS = 14
_TYPES = {"single": TYPE_SINGLE, "twin": TYPE_TWIN}


def _choice(options: list[str], translation_key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options, translation_key=translation_key, mode=selector.SelectSelectorMode.DROPDOWN
        )
    )


def _setting_selector(setting: Setting, limits: list[float] | None) -> selector.Selector:
    if setting.boolean:
        return selector.BooleanSelector()
    if setting.options:
        return _choice(list(setting.options), "priority")
    config = selector.NumberSelectorConfig(mode=selector.NumberSelectorMode.BOX)
    if limits:
        config.update(min=limits[0], max=limits[1], step=limits[2])
    if setting.unit:
        config["unit_of_measurement"] = setting.unit
    return selector.NumberSelector(config)


class NodeSteps:
    """Seiten eines Knotens, gemeinsam für das Hinzufügen und das spätere Einstellen."""

    hass: HomeAssistant

    def __init__(self) -> None:
        """Knoten wählt der Flow."""
        self._nodes: dict[str, Node] = {}
        self._mac: str | None = None
        self._config: dict[str, Any] = {}  # Antwort des Knotens, der gerade eingerichtet wird
        self._others: dict[str, dict[str, Any]] = {}  # Einstellungen der anderen Knoten

    @property
    def _node(self) -> Node:
        assert self._mac is not None
        return self._nodes[self._mac]

    def _room_options(self) -> dict[str, Any] | None:
        """Bisherige Raumwerte und Anwesenheit; None = noch nichts gewählt, also Vorschlag zeigen."""
        return None

    async def _async_save_room(self, settings: dict[str, Any]) -> ConfigFlowResult:
        raise NotImplementedError

    async def _async_identity_saved(self, restart: bool) -> ConfigFlowResult:
        raise NotImplementedError

    async def async_step_node_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Raumwerte und Anwesenheit eines Knotens."""
        node = self._node
        own_sensor = node.has_own_room_sensor(self.hass)
        current = self._room_options()
        errors: dict[str, str] = {}

        if user_input is not None:
            temperature = user_input.get(CONF_ROOM_TEMPERATURE)
            humidity = user_input.get(CONF_ROOM_HUMIDITY)
            if node.owns(self.hass, temperature) or node.owns(self.hass, humidity):
                errors["base"] = "own_device"
            elif error := _validate_pair(self.hass, temperature, humidity):
                errors["base"] = error
            else:
                settings: dict[str, Any] = {CONF_PRESENCE: list(user_input.get(CONF_PRESENCE, []))}
                if temperature:
                    settings[CONF_ROOM_TEMPERATURE] = temperature
                    settings[CONF_ROOM_HUMIDITY] = humidity
                return await self._async_save_room(settings)
            current = user_input

        if current is None:
            # Noch nicht eingestellt: Vorschlag aus dem Bereich des Knotens
            temp, hum = suggest_room_sources(self.hass, node)
            current = {
                CONF_ROOM_TEMPERATURE: temp,
                CONF_ROOM_HUMIDITY: hum,
                CONF_PRESENCE: suggest_presence(self.hass, node),
            }
        schema = {
            vol.Optional(
                CONF_ROOM_TEMPERATURE,
                description={"suggested_value": current.get(CONF_ROOM_TEMPERATURE)},
            ): _sensor_selector(SensorDeviceClass.TEMPERATURE),
            vol.Optional(
                CONF_ROOM_HUMIDITY,
                description={"suggested_value": current.get(CONF_ROOM_HUMIDITY)},
            ): _sensor_selector(SensorDeviceClass.HUMIDITY),
            vol.Optional(
                CONF_PRESENCE, description={"suggested_value": current.get(CONF_PRESENCE, [])}
            ): selector.EntitySelector(selector.EntitySelectorConfig(domain=PRESENCE_DOMAINS, multiple=True)),
        }
        return self.async_show_form(
            # Knoten mit eigenem Raumsensor: gleiche Felder, eigener Text
            step_id="node_own_sensor" if own_sensor else "node_settings",
            data_schema=vol.Schema(schema),
            errors=errors,
            description_placeholders={
                "node": node.name,
                "firmware": node.version_text(self.hass) or "?",
            },
        )

    async_step_node_own_sensor = async_step_node_settings

    def _remember(self, values: dict[str, Any]) -> None:
        if (hub := loaded_hub(self.hass)) is not None:
            hub.async_settings_read(hub.nodes.get(self._node.mac, self._node), values)

    async def _async_read_others(self) -> bool:
        """Zone und Adresse der anderen Knoten; False, wenn einer davon gerade nicht antwortet."""
        self._others = {}
        complete = True
        for mac, node in self._nodes.items():
            if mac == self._mac:
                continue
            if supports_setup(self.hass, node):
                try:
                    self._others[mac] = (await async_read_config(self.hass, node))["werte"]
                except ConfigError:
                    complete = False
            elif node.has_settings(self.hass):
                complete = False
            elif node.available(self.hass) and (label := node.value(self.hass, "zone")):
                # ältere Firmware kennt nur Unten und Oben
                zone = next((z for z, name in DEFAULT_ZONES.items() if name == label), None)
                if zone is not None:
                    self._others[mac] = {"zone": zone, "adresse": node.address(self.hass) or 0}
        return complete

    def _zones(self) -> dict[str, int]:
        """Vorhandene Zonen: Name -> Kennung am Bus."""
        zones: dict[str, int] = {}
        for values in self._others.values():
            if values.get("adresse"):  # ohne Adresse steht die Zone noch auf der Vorgabe
                zones.setdefault(zone_label(values), int(values["zone"]))
        return zones

    def _used(self) -> set[int]:
        """Vergebene Adressen: im ganzen Haus eindeutig, sie bestimmen den Sendeplatz am Bus."""
        return {int(v["adresse"]) for v in self._others.values() if v["adresse"]}

    async def async_step_identity(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Name, Zone, Adresse, Gerätetyp und gesteckte Sensoren."""
        values = self._config["werte"]
        errors: dict[str, str] = {}
        complete = await self._async_read_others()
        zones = self._zones()
        if values["adresse"]:
            zones.setdefault(zone_label(values), int(values["zone"]))
        placeholders = {"node": self._node.name, "error": ""}

        if user_input is not None:
            label = user_input["zone"].strip()
            zone = next((z for name, z in zones.items() if name.casefold() == label.casefold()), None)
            if zone is not None:
                label = next(name for name, z in zones.items() if z == zone)
            address = int(user_input["address"])
            name = user_input["name"].strip()
            if not name or not label:
                errors["base"] = "name_missing"
            elif max(len(name.encode()), len(label.encode())) > 40:
                errors["base"] = "name_too_long"
            elif zone is None and not complete:
                # Die freie Kennung lässt sich nur bestimmen, wenn alle Knoten antworten
                errors["zone"] = "nodes_offline"
            elif address in self._used():
                errors["address"] = "address_taken"
            else:
                if zone is None:
                    # 0 und 1 bleiben Unten und Oben vorbehalten, wie bei Knoten mit älterer Firmware
                    free = [z for z, name in DEFAULT_ZONES.items() if name.casefold() == label.casefold()]
                    free += range(len(DEFAULT_ZONES), 256)
                    zone = next(z for z in free if z not in zones.values())
                new = {
                    "name": name,
                    "zone": zone,
                    "zone_name": label,
                    "adresse": address,
                    "typ": _TYPES[user_input["type"]],
                    **{key: SENSOR_MODES.index(user_input[key]) for key in SENSORS},
                }
                try:
                    restart = await async_write_config(self.hass, self._node, new)
                    self._remember({**values, **new})
                    self._rename(name)
                    if restart:
                        # Typ und Sensoren wirken erst nach einem Neustart
                        await async_command(self.hass, self._node, "neustart")
                    return await self._async_identity_saved(restart)
                except ConfigError as err:
                    errors["base"] = "write_failed"
                    placeholders["error"] = f"\n\n{err}"
            current = user_input
        else:
            configured = bool(values["adresse"])
            label = zone_label(values)
            kind = (
                values["typ"]
                if values["typ"] != TYPE_OPEN
                else self._config.get("vorschlag_typ", TYPE_SINGLE)
            )
            free = [a for a in range(1, MAX_ADDRESS + 1) if a not in self._used()]
            current = {
                "name": values["name"] or self._node.short_name(),
                "zone": label,
                "address": values["adresse"] if configured else (free[0] if free else 1),
                "type": "twin" if kind == TYPE_TWIN else "single",
                **{key: SENSOR_MODES[values[key]] for key in SENSORS},
            }

        found = [key.upper() for key in SENSORS if self._config["sensoren"].get(key, {}).get("gefunden")]
        placeholders["found"] = ", ".join(found) or "–"
        placeholders["suggestion"] = "Twin" if self._config.get("vorschlag_typ") == TYPE_TWIN else "Single"
        schema: dict[Any, Any] = {
            vol.Required("name"): selector.TextSelector(),
            vol.Required("zone"): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=sorted(zones, key=lambda name: zones[name]) or list(DEFAULT_ZONES.values()),
                    custom_value=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required("address"): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=1, max=MAX_ADDRESS, step=1, mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Required("type"): _choice(list(_TYPES), "node_type"),
            **{vol.Required(key): _choice(SENSOR_MODES, "sensor_mode") for key in SENSORS},
        }
        return self.async_show_form(
            step_id="identity",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(schema), current),
            errors=errors,
            description_placeholders=placeholders,
        )

    def _rename(self, name: str) -> None:
        """Gerät in Home Assistant wie den Knoten nennen (Entity-IDs bleiben)."""
        dr.async_get(self.hass).async_update_device(self._node.device_id, name_by_user=name)
        self._node.name = name


class LueftungsConfigFlow(NodeSteps, ConfigFlow, domain=DOMAIN):
    """Einrichtung: zuerst das Haus (Außenluft), danach jeder Knoten, meist über "Entdeckt"."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Außentemperatur und -feuchte wählen; ist das Haus schon eingerichtet, einen Knoten hinzufügen."""
        if house_entry(self.hass) is not None:
            return await self.async_step_node()
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(
                title="Lüftungsknoten",
                data={},
                options={
                    CONF_OUTDOOR_TEMPERATURE: user_input.get(CONF_OUTDOOR_TEMPERATURE),
                    CONF_OUTDOOR_HUMIDITY: user_input.get(CONF_OUTDOOR_HUMIDITY),
                },
            )
        return self.async_show_form(
            step_id="user",
            data_schema=_outdoor_schema({}),
            description_placeholders={"count": str(len(discover_nodes(self.hass)))},
        )

    async def async_step_node(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Knoten von Hand wählen, auch einen früher ignorierten."""
        known = {
            entry.unique_id for entry in self.hass.config_entries.async_entries(DOMAIN, include_ignore=False)
        }
        self._nodes = discover_nodes(self.hass)
        new = {mac: node for mac, node in self._nodes.items() if mac not in known}
        if not new:
            return self.async_abort(reason="no_new_nodes")
        if user_input is not None:
            return await self._async_select(user_input["node"])
        return self.async_show_form(step_id="node", data_schema=self._node_schema(new))

    def _node_schema(self, nodes: dict[str, Node]) -> vol.Schema:
        options = []
        for mac, node in sorted(nodes.items(), key=lambda item: item[1].name):
            label = node.name
            if area := area_name(self.hass, node.area_id):
                label += f" ({area})"
            version = node.version_text(self.hass)
            label += f" · {version or '?'}"
            if not node.firmware_ok(self.hass):
                label += " · < 2.10.0"
            options.append(selector.SelectOptionDict(value=mac, label=label))
        return vol.Schema(
            {
                vol.Required("node"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.DROPDOWN)
                )
            }
        )

    async def async_step_integration_discovery(self, discovery_info: dict[str, Any]) -> ConfigFlowResult:
        """Der Hub hat einen verbundenen Knoten ohne Eintrag gefunden."""
        return await self._async_select(discovery_info[CONF_MAC])

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Knoten aus dem Eintrag des Hauses übernehmen (bis 0.7), ohne Rückfrage."""
        await self.async_set_unique_id(import_data[CONF_MAC], raise_on_progress=False)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=import_data["name"],
            data={CONF_MAC: import_data[CONF_MAC]},
            options=import_data["options"],
        )

    async def _async_select(self, mac: str) -> ConfigFlowResult:
        # Von Hand gewählt geht vor: Ein offener Vorschlag für denselben Knoten endet mit dem Anlegen
        await self.async_set_unique_id(mac, raise_on_progress=self.source != SOURCE_USER)
        self._abort_if_unique_id_configured()
        self._mac = mac
        if not self._find_node():
            return self.async_abort(reason="node_gone")
        self.context["title_placeholders"] = {"name": self._node.name}
        return await self.async_step_confirm()

    def _find_node(self) -> bool:
        """Knoten neu lesen: Ein Vorschlag kann lange offen stehen."""
        self._nodes = discover_nodes(self.hass)
        return self._mac in self._nodes

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Knoten bestätigen und seinen Bereich wählen; daraus kommen die Vorschläge für Raumwerte."""
        if not self._find_node():
            return self.async_abort(reason="node_gone")
        node = self._node
        errors: dict[str, str] = {}
        error = ""
        if user_input is not None:
            if area_id := user_input.get("area"):
                dr.async_get(self.hass).async_update_device(node.device_id, area_id=area_id)
                node.area_id = area_id
            if not node.has_settings(self.hass):
                return await self.async_step_node_settings()  # ältere Firmware: am Gerät selbst eingerichtet
            try:
                self._config = await async_read_config(self.hass, node)
                return await self.async_step_identity()
            except ConfigError as err:
                errors["base"] = "node_failed"
                error = f"\n\n{err}"
        schema = vol.Schema(
            {vol.Optional("area", description={"suggested_value": node.area_id}): selector.AreaSelector()}
        )
        return self.async_show_form(
            step_id="confirm",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "node": node.name,
                "firmware": node.version_text(self.hass) or "?",
                "error": error,
            },
        )

    async def _async_identity_saved(self, restart: bool) -> ConfigFlowResult:
        return await self.async_step_node_settings()

    async def _async_save_room(self, settings: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(title=self._node.name, data={CONF_MAC: self._mac}, options=settings)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Eigenes "Konfigurieren" für das Haus und für jeden Knoten."""
        return NodeOptionsFlow() if is_node_entry(config_entry) else HouseOptionsFlow()


class HouseOptionsFlow(NodeSteps, OptionsFlow):
    """Haus: Außenluft und Zonen."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Menü."""
        self._nodes = discover_nodes(self.hass)
        return self.async_show_menu(step_id="init", menu_options=MENU)

    async def async_step_outdoor(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Quelle der Außenluft; wirkt sofort (die Integration lädt neu)."""
        options = self.config_entry.options
        if user_input is not None:
            new = {key: user_input.get(key) for key in (CONF_OUTDOOR_TEMPERATURE, CONF_OUTDOOR_HUMIDITY)}
            self.hass.config_entries.async_update_entry(self.config_entry, options={**options, **new})
            return await self.async_step_init()
        return self.async_show_form(step_id="outdoor", data_schema=_outdoor_schema(dict(options)))

    async def async_step_zones(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Zone umbenennen: der Name steht in jedem Knoten der Zone, die Kennung am Bus bleibt."""
        self._mac = None
        complete = await self._async_read_others()
        zones = self._zones()
        if not zones:
            return self.async_abort(reason="no_zones")
        errors: dict[str, str] = {}
        error = ""
        if user_input is not None:
            zone = zones.get(user_input["zone"])
            label = user_input["zone_name"].strip()
            members = {m: v for m, v in self._others.items() if v["zone"] == zone and v["adresse"]}
            if zone is None or not label:
                errors["base"] = "name_missing"
            elif len(label.encode()) > 40:
                errors["base"] = "name_too_long"
            elif any(name.casefold() == label.casefold() and z != zone for name, z in zones.items()):
                errors["zone_name"] = "zone_exists"
            elif not complete:
                errors["base"] = "zone_nodes_offline"
            elif any("zone_name" not in values for values in members.values()):
                errors["base"] = "zone_old_firmware"
            else:
                try:
                    for mac in members:
                        await async_write_config(self.hass, self._nodes[mac], {"zone_name": label})
                except ConfigError as err:
                    errors["base"] = "write_failed"
                    error = f"\n\n{err}"
                else:
                    # Neu laden: liest die Einstellungen neu und benennt das Gerät der Zone um
                    self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
                    return await self.async_step_init()
        schema = vol.Schema(
            {
                vol.Required("zone"): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=sorted(zones, key=lambda name: zones[name]),
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required("zone_name"): selector.TextSelector(),
            }
        )
        return self.async_show_form(
            step_id="zones",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or {}),
            errors=errors,
            description_placeholders={"error": error},
        )

    async def async_step_done(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Schließen; gespeichert ist schon alles."""
        return self.async_create_entry(data=dict(self.config_entry.options))


class NodeOptionsFlow(NodeSteps, OptionsFlow):
    """Knoten: Raumwerte und Anwesenheit; ab Firmware 2.12.0 auch, was er selbst speichert."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Einstellungen frisch lesen und das Menü zeigen."""
        self._mac = self.config_entry.data[CONF_MAC]
        self._nodes = discover_nodes(self.hass)
        if self._mac not in self._nodes:
            return self.async_abort(reason="node_gone")
        try:
            self._config = await async_read_config(self.hass, self._node)
        except ConfigError:
            return self._show_limited_menu()
        self._remember(self._config["werte"])
        return self.async_show_menu(
            step_id="node_menu",
            menu_options=NODE_MENU,
            description_placeholders=self._title,
        )

    async_step_node_menu = async_step_init

    @property
    def _title(self) -> dict[str, str]:
        return {"node": self._node.name, "firmware": SETTINGS_FIRMWARE}

    async def async_step_node_offline(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Menü ohne Verbindung zum Knoten."""
        return self._show_limited_menu()

    def _show_limited_menu(self) -> ConfigFlowResult:
        """Nicht verbunden, gerade im Neustart oder ältere Firmware: nur, was Home Assistant speichert."""
        return self.async_show_menu(
            step_id="node_offline",
            menu_options=OFFLINE_MENU,
            description_placeholders=self._title,
        )

    def _room_options(self) -> dict[str, Any] | None:
        return dict(self.config_entry.options) or None

    async def _async_save_room(self, settings: dict[str, Any]) -> ConfigFlowResult:
        self.hass.config_entries.async_update_entry(self.config_entry, options=settings)
        return await self.async_step_init()

    async def _async_identity_saved(self, restart: bool) -> ConfigFlowResult:
        self.hass.config_entries.async_update_entry(self.config_entry, title=self._node.name)
        # Beim Neustart antwortet der Knoten erst nach einigen Sekunden wieder
        return self._show_limited_menu() if restart else await self.async_step_init()

    async def _async_run(self, command: str) -> ConfigFlowResult:
        try:
            await async_command(self.hass, self._node, command)
        except ConfigError as err:
            return self.async_abort(reason="node_failed", description_placeholders={"error": str(err)})
        return self._show_limited_menu() if command == "neustart" else await self.async_step_init()

    async def async_step_identify(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Lüfter kurz laufen lassen, um den Knoten zu finden."""
        return await self._async_run("erkennen")

    async def async_step_restart(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Knoten neu starten."""
        return await self._async_run("neustart")

    async def _async_settings_form(self, step_id: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        """Formular aus FORMS; Fühler und Richtung des zweiten Lüfters nur beim Twin."""
        values = self._config["werte"]
        fields = {
            name: setting
            for name, setting in FORMS[step_id].items()
            if setting.key in values
            and (values["typ"] == TYPE_TWIN or name not in ("ntc_3", "ntc_4", "swap_2"))
        }
        errors: dict[str, str] = {}
        error = ""
        if user_input is not None:
            new = {
                setting.key: setting.options.index(user_input[name]) if setting.options else user_input[name]
                for name, setting in fields.items()
            }
            try:
                await async_write_config(self.hass, self._node, new)
                return await self.async_step_init()
            except ConfigError as err:
                errors["base"] = "write_failed"
                error = f"\n\n{err}"
        current = user_input or {
            name: setting.options[values[setting.key]] if setting.options else values[setting.key]
            for name, setting in fields.items()
        }
        limits = self._config["grenzen"]
        schema = vol.Schema(
            {
                vol.Required(name): _setting_selector(setting, limits.get(setting.key))
                for name, setting in fields.items()
            }
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, current),
            errors=errors,
            description_placeholders={"node": self._node.name, "error": error},
        )

    async def async_step_calibration(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Temperaturfühler abgleichen, Drehrichtung, Abtauen."""
        return await self._async_settings_form("calibration", user_input)

    async def async_step_humidity(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Feuchte-Boost und Entfeuchten."""
        return await self._async_settings_form("humidity", user_input)

    async def async_step_window(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Beschlagschutz."""
        return await self._async_settings_form("window", user_input)

    async def async_step_done(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Schließen; gespeichert ist schon alles."""
        return self.async_create_entry(data=dict(self.config_entry.options))
