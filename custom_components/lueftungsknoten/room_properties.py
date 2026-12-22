"""Anbindung an die Integration Raumeigenschaften (ha_room_properties).

Lesen: je Bereich eines Knotens die Heizungsgruppe/das Thermostat (Raumwerte aus ``current_temperature`` und
``current_humidity`` desselben Geräts), die Fenster (Kontakte, Antriebe) und den Behang davor.

Veröffentlichen: je Knoten ein Element Lüftung über ``api.register_source()``: System, Lüfter,
Betriebsart und in welcher Entität Zustand, Stärke, Raumwerte, WRG, Störung und Raumlogik stehen.
Raumeigenschaften schlägt das Element vor; der Nutzer übernimmt es dort.

Raumeigenschaften ist optional: Fehlt es oder ist es zu alt, läuft alles ohne diese Daten.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import logging
from types import ModuleType
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry, ConfigEntryChange
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN

if TYPE_CHECKING:
    from .node import Node

_LOGGER = logging.getLogger(__name__)

RP_DOMAIN = "ha_room_properties"
SOURCE_NAME = "Lüftungsknoten"

# Feld der Lüftung in Raumeigenschaften -> Knoten-Entitäten (die erste vorhandene)
PUBLISHED_FIELDS: dict[str, tuple[str, ...]] = {
    "fan_entity": ("fan",),
    "mode_entity": ("mode",),
    "state_entity": ("state",),
    "strength_entity": ("strength",),
    "co2_entity": ("co2",),
    "heat_recovery_entity": ("hrv_1_day", "hrv_1"),
    "problem_entity": ("fan_fault",),
    "room_logic_entity": ("room_logic",),
}


def load_api() -> ModuleType | None:
    """Öffentliche API von Raumeigenschaften, None wenn nicht installiert."""
    try:
        from custom_components.ha_room_properties import api  # noqa: PLC0415
    except ImportError:
        return None
    # Abfrage nach Namen (query) ab Raumeigenschaften 0.2.0, API_VERSION 2
    if getattr(api, "API_VERSION", 0) < 2 or not hasattr(api, "query"):
        return None
    return api


def _entities(value: Any) -> list[str]:
    """Liste von Entity-IDs; None/UNKNOWN/sonstiges = leer."""
    if isinstance(value, (list, tuple)):
        return [v for v in value if isinstance(v, str)]
    return []


@dataclass(frozen=True)
class RoomInfo:
    """Was Raumeigenschaften über den Bereich eines Knotens weiß."""

    # Thermostat/Heizungsgruppe mit current_temperature/current_humidity
    climate_entity: str | None = None
    # Fenster: {"name", "kind", "contacts", "covers", "actuators"}
    windows: tuple[dict[str, Any], ...] = ()


@dataclass
class RoomPropertiesLink:
    """Liest Raumeigenschaften und bietet dort die Knoten an."""

    hass: HomeAssistant
    get_nodes: Callable[[], dict[str, Node]]
    on_change: Callable[[], None]
    api: ModuleType | None = None
    rooms: dict[str, RoomInfo] = field(default_factory=dict)
    _unsubs: list[CALLBACK_TYPE] = field(default_factory=list)

    @callback
    def async_start(self) -> None:
        """Quelle anmelden, Änderungen abonnieren."""
        self.api = load_api()
        self._unsubs.append(
            async_dispatcher_connect(self.hass, SIGNAL_CONFIG_ENTRY_CHANGED, self._on_entry_changed)
        )
        if self.api is None:
            return
        if hasattr(self.api, "register_source"):
            self._unsubs.append(self.api.register_source(self.hass, DOMAIN, SOURCE_NAME, self._elements))
        self._unsubs.append(async_dispatcher_connect(self.hass, self.api.SIGNAL_UPDATED, self._on_update))
        self.refresh()

    @callback
    def async_stop(self) -> None:
        """Abmelden."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    @callback
    def nodes_changed(self) -> None:
        """Knoten oder ihre Entitäten haben sich geändert: Raumeigenschaften neu lesen lassen."""
        if self.api is not None and hasattr(self.api, "source_changed"):
            self.api.source_changed(self.hass, DOMAIN)
        self.refresh()

    @property
    def loaded(self) -> bool:
        """Raumeigenschaften läuft."""
        return self.api is not None and self.api.is_loaded(self.hass)

    # ---------------------------------------------------------------- lesen

    @callback
    def refresh(self) -> None:
        """Raumdaten für die Bereiche der Knoten neu lesen."""
        rooms: dict[str, RoomInfo] = {}
        if self.loaded:
            assert self.api is not None
            areas = {n.area_id for n in self.get_nodes().values() if n.area_id}
            for area_id in areas:
                try:
                    rooms[area_id] = self._room(area_id)
                except (AttributeError, TypeError, ValueError):
                    _LOGGER.debug("Raumeigenschaften für %s nicht lesbar", area_id, exc_info=True)
        if rooms != self.rooms:
            self.rooms = rooms
            self.on_change()

    def _room(self, area_id: str) -> RoomInfo:
        assert self.api is not None
        query = self.api.query
        climate = None
        # Nur Heizen/Kühlen dieses Raums; das Gerät muss Raumtemperatur und -feuchte kennen
        for item in query(self.hass, "climate", ["climate_entity"], area_id=area_id, include_shared=False):
            entity_id = item.get("climate_entity")
            state = self.hass.states.get(entity_id) if isinstance(entity_id, str) else None
            if state is not None and "current_temperature" in state.attributes:
                climate = entity_id
                break
        windows = tuple(
            {
                "name": w.get("name") or w.title,
                "kind": w.get("kind"),
                "contacts": _entities(w.get("contacts")),
                "covers": _entities(w.get("covers")),
                "actuators": _entities(w.get("actuators")),
            }
            for w in query(
                self.hass, "window", ["name", "kind", "contacts", "covers", "actuators"], area_id=area_id
            )
        )
        return RoomInfo(climate_entity=climate, windows=windows)

    def room(self, node: Node) -> RoomInfo | None:
        """Raumdaten des Bereichs eines Knotens."""
        return self.rooms.get(node.area_id) if node.area_id else None

    def watched_entities(self) -> set[str]:
        """Entitäten, deren Zustand die Anzeige oder das Senden betrifft."""
        found: set[str] = set()
        for room in self.rooms.values():
            if room.climate_entity:
                found.add(room.climate_entity)
            for window in room.windows:
                found.update(window["contacts"])
        return found

    @callback
    def _on_update(self, update: Any) -> None:
        if {"climate", "window"} & set(getattr(update, "types", ())):
            self.refresh()

    @callback
    def _on_entry_changed(self, change: ConfigEntryChange, entry: ConfigEntry) -> None:
        # Raumeigenschaften geladen, entladen oder entfernt
        if entry.domain != RP_DOMAIN:
            return
        if self.api is None:
            self.async_stop()
            self.async_start()
            return
        self.refresh()

    # ---------------------------------------------------------------- veröffentlichen

    def _elements(self, hass: HomeAssistant) -> list[Any]:
        """Je Knoten ein Element Lüftung (Aufruf durch Raumeigenschaften)."""
        assert self.api is not None
        result = []
        for node in self.get_nodes().values():
            values: dict[str, Any] = {
                "system": "decentral_pushpull",
                "air_role": "both",
                "heat_recovery": True,
            }
            for field_key, node_keys in PUBLISHED_FIELDS.items():
                for node_key in node_keys:
                    if entity_id := node.entity_id(node_key):
                        values[field_key] = entity_id
                        break
            if node.has_own_room_sensor(hass):
                values["temperature_entity"] = node.entity_id("room_temperature")
                values["humidity_entity"] = node.entity_id("room_humidity")
            result.append(
                self.api.SourceElement(
                    key=node.mac,
                    type="ventilation",
                    area_ids=(node.area_id,) if node.area_id else (),
                    name=f"Lüftung {node.short_name()}",
                    values=values,
                    label=f"Lüftungsknoten {node.short_name()}",
                    members=tuple(node.entities.values()),
                )
            )
        return result
