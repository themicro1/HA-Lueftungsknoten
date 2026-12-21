"""Config Flow und Options Flow."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er, selector
import voluptuous as vol

from .const import (
    CONF_NODES,
    CONF_OUTDOOR_HUMIDITY,
    CONF_OUTDOOR_TEMPERATURE,
    CONF_PRESENCE,
    CONF_ROOM_HUMIDITY,
    CONF_ROOM_TEMPERATURE,
    DOMAIN,
)
from .node import Node, area_name, discover_nodes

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
        if entry.domain != "sensor" or entry.disabled_by or entry.device_id in (None, node.device_id):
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
        if entry.device_id == node.device_id:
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


class LueftungsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung: Quelle der Außenluft."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Außentemperatur und -feuchte wählen."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        nodes = discover_nodes(self.hass)
        if user_input is not None:
            return self.async_create_entry(
                title="Lüftungsknoten",
                data={},
                options={
                    CONF_OUTDOOR_TEMPERATURE: user_input.get(CONF_OUTDOOR_TEMPERATURE),
                    CONF_OUTDOOR_HUMIDITY: user_input.get(CONF_OUTDOOR_HUMIDITY),
                    CONF_NODES: {},
                },
            )
        return self.async_show_form(
            step_id="user",
            data_schema=_outdoor_schema({}),
            description_placeholders={"count": str(len(nodes))},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LueftungsOptionsFlow:
        """Options Flow."""
        return LueftungsOptionsFlow()


class LueftungsOptionsFlow(OptionsFlow):
    """Außenluft ändern, je Knoten Raumwerte und Anwesenheit einstellen."""

    def __init__(self) -> None:
        """Arbeitskopie der Optionen."""
        self._options: dict[str, Any] | None = None
        self._nodes: dict[str, Node] = {}
        self._mac: str | None = None

    @property
    def options(self) -> dict[str, Any]:
        """Arbeitskopie (beim ersten Zugriff aus dem Entry)."""
        if self._options is None:
            self._options = dict(self.config_entry.options)
            self._options[CONF_NODES] = {
                mac: dict(opts) for mac, opts in self._options.get(CONF_NODES, {}).items()
            }
        return self._options

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Menü."""
        self._nodes = discover_nodes(self.hass)
        return self.async_show_menu(step_id="init", menu_options=["outdoor", "node", "save"])

    async def async_step_outdoor(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Quelle der Außenluft."""
        if user_input is not None:
            self.options[CONF_OUTDOOR_TEMPERATURE] = user_input.get(CONF_OUTDOOR_TEMPERATURE)
            self.options[CONF_OUTDOOR_HUMIDITY] = user_input.get(CONF_OUTDOOR_HUMIDITY)
            return self.async_show_menu(step_id="init", menu_options=["outdoor", "node", "save"])
        return self.async_show_form(step_id="outdoor", data_schema=_outdoor_schema(self.options))

    async def async_step_node(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Knoten wählen."""
        if not self._nodes:
            return self.async_abort(reason="no_nodes")
        if user_input is not None:
            self._mac = user_input["node"]
            return await self.async_step_node_settings()
        options = []
        for mac, node in sorted(self._nodes.items(), key=lambda item: item[1].name):
            label = node.name
            if area := area_name(self.hass, node.area_id):
                label += f" ({area})"
            version = node.version_text(self.hass)
            label += f" · {version or '?'}"
            if not node.firmware_ok(self.hass):
                label += " · < 2.10.0"
            options.append(selector.SelectOptionDict(value=mac, label=label))
        return self.async_show_form(
            step_id="node",
            data_schema=vol.Schema(
                {
                    vol.Required("node"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options, mode=selector.SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
        )

    async def async_step_node_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Raumwerte und Anwesenheit eines Knotens."""
        assert self._mac is not None
        node = self._nodes[self._mac]
        own_sensor = node.has_own_room_sensor(self.hass)
        current = self.options[CONF_NODES].get(self._mac)
        errors: dict[str, str] = {}

        if user_input is not None:
            temperature = user_input.get(CONF_ROOM_TEMPERATURE)
            humidity = user_input.get(CONF_ROOM_HUMIDITY)
            if not own_sensor and (error := _validate_pair(self.hass, temperature, humidity)):
                errors["base"] = error
            else:
                settings: dict[str, Any] = {CONF_PRESENCE: list(user_input.get(CONF_PRESENCE, []))}
                if not own_sensor and temperature:
                    settings[CONF_ROOM_TEMPERATURE] = temperature
                    settings[CONF_ROOM_HUMIDITY] = humidity
                self.options[CONF_NODES][self._mac] = settings
                return self.async_show_menu(step_id="init", menu_options=["outdoor", "node", "save"])

        if current is None:
            # Noch nicht eingestellt: Vorschlag aus dem Bereich des Knotens
            temp, hum = (None, None) if own_sensor else suggest_room_sources(self.hass, node)
            current = {
                CONF_ROOM_TEMPERATURE: temp,
                CONF_ROOM_HUMIDITY: hum,
                CONF_PRESENCE: suggest_presence(self.hass, node),
            }
        schema: dict[Any, Any] = {}
        if not own_sensor:
            schema[
                vol.Optional(
                    CONF_ROOM_TEMPERATURE,
                    description={"suggested_value": current.get(CONF_ROOM_TEMPERATURE)},
                )
            ] = _sensor_selector(SensorDeviceClass.TEMPERATURE)
            schema[
                vol.Optional(
                    CONF_ROOM_HUMIDITY,
                    description={"suggested_value": current.get(CONF_ROOM_HUMIDITY)},
                )
            ] = _sensor_selector(SensorDeviceClass.HUMIDITY)
        schema[
            vol.Optional(CONF_PRESENCE, description={"suggested_value": current.get(CONF_PRESENCE, [])})
        ] = selector.EntitySelector(selector.EntitySelectorConfig(domain=PRESENCE_DOMAINS, multiple=True))
        return self.async_show_form(
            # Knoten mit eigenem Raumsensor: nur Anwesenheit (eigener Text)
            step_id="node_presence" if own_sensor else "node_settings",
            data_schema=vol.Schema(schema),
            errors=errors,
            description_placeholders={
                "node": node.name,
                "firmware": node.version_text(self.hass) or "?",
            },
        )

    async_step_node_presence = async_step_node_settings

    async def async_step_save(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Speichern."""
        return self.async_create_entry(data=self.options)
