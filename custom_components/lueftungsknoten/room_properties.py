"""Anbindung an die Integration Raumeigenschaften (ha_room_properties).

Lesen: je Bereich eines Knotens die Heizungsgruppe/das Thermostat (Raumwerte aus ``current_temperature`` und
``current_humidity`` desselben Geräts), die Fenster (Kontakte, Antriebe) und den Behang davor.

Veröffentlichen: je Knoten ein Element Lüftung über ``api.register_source()``: System, Lüfter,
Betriebsart und in welcher Entität Zustand, Stärke, Raumwerte, WRG, Störung und Raumlogik stehen.
Eindeutige Elemente übernimmt Raumeigenschaften direkt (dort abschaltbar), sonst als Vorschlag.

Raumeigenschaften ist optional: Fehlt es, läuft alles ohne diese Daten.

API-Versionen: Raumeigenschaften nennt eine Version „current“ (steigt bei jeder neuen oder
geänderten Funktion) und „compatible“ (steigt nur bei Breaking Changes). Weicht „current“ von der
hier erwarteten ab, gibt es eine Warnung, sonst ändert sich nichts. Passt „compatible“ nicht, wird
Raumeigenschaften nicht mehr aufgerufen und mit den zuletzt gespeicherten Raumdaten
weitergearbeitet. Gewarnt wird beim Start und einmal täglich (Log und Reparatur-Hinweis). Die
gelesenen Raumdaten werden gespeichert, damit sie auch beim Start, solange Raumeigenschaften noch
nicht geladen ist, und bei einem Fehler weiter gelten.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import timedelta
import logging
from types import ModuleType
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry, ConfigEntryChange
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import DOMAIN

if TYPE_CHECKING:
    from .node import Node

_LOGGER = logging.getLogger(__name__)

RP_DOMAIN = "ha_room_properties"
SOURCE_NAME = "Lüftungsknoten"

# API-Versionen von Raumeigenschaften, gegen die diese Integration gebaut und getestet ist
# (current 5 / compatible 3: weitere Werte für climate.generator;
# hier nicht benutzt, Abfrage und Anmeldung sind unverändert)
EXPECTED_CURRENT = 5
EXPECTED_COMPATIBLE = 3
# Ohne „compatible“ (Raumeigenschaften bis 0.2.0): Abfrage nach Namen gibt es ab API_VERSION 2
MIN_API_VERSION = 2

STATUS_OK = "ok"
STATUS_CURRENT_DIFFERS = "current_differs"
STATUS_INCOMPATIBLE = "incompatible"
STATUS_MISSING = "missing"

ISSUE_ID = "room_properties_api"
WARN_INTERVAL = timedelta(days=1)
STORE_VERSION = 1
SAVE_DELAY = 10

# Feld der Lüftung in Raumeigenschaften -> Knoten-Entitäten (die erste vorhandene)
PUBLISHED_FIELDS: dict[str, tuple[str, ...]] = {
    "fan_entity": ("fan",),
    "mode_entity": ("mode",),
    "state_entity": ("state",),
    "strength_entity": ("strength",),
    "co2_entity": ("co2",),
    "heat_recovery_entity": ("hrv_1_day", "hrv_1_mean", "hrv_1"),
    "problem_entity": ("fan_fault",),
    "room_logic_entity": ("room_logic",),
}


def load_api() -> ModuleType | None:
    """Öffentliche API von Raumeigenschaften, None wenn nicht installiert."""
    try:
        from custom_components.ha_room_properties import api  # noqa: PLC0415
    except Exception:  # eine kaputte fremde Integration darf uns nicht stören
        return None
    return api


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def api_versions(api: ModuleType) -> tuple[int | None, int | None]:
    """(current, compatible) der API von Raumeigenschaften.

    Gelesen aus ``API_VERSION_CURRENT``/``API_VERSION_COMPATIBLE`` oder ``API_VERSIONS`` (Mapping mit
    "current" und "compatible"); fehlen sie (bis 0.2.0), gilt ``API_VERSION`` für beide.
    """
    current = _int(getattr(api, "API_VERSION_CURRENT", None))
    compatible = _int(getattr(api, "API_VERSION_COMPATIBLE", None))
    versions = getattr(api, "API_VERSIONS", None)
    if isinstance(versions, Mapping):
        current = current if current is not None else _int(versions.get("current"))
        compatible = compatible if compatible is not None else _int(versions.get("compatible"))
    legacy = _int(getattr(api, "API_VERSION", None))
    if current is None:
        current = legacy
    if compatible is None and legacy is not None:
        # Alte Zählung: nur ab der Abfrage nach Namen nutzbar
        compatible = EXPECTED_COMPATIBLE if legacy >= MIN_API_VERSION else legacy
    return current, compatible


def api_status(api: ModuleType | None) -> str:
    """Wie gut die installierte API zu dieser Integration passt."""
    if api is None:
        return STATUS_MISSING
    if not hasattr(api, "query"):
        return STATUS_INCOMPATIBLE
    check = getattr(api, "check_version", None)
    if callable(check):
        try:
            result = check(EXPECTED_CURRENT, EXPECTED_COMPATIBLE)
        except Exception:
            return STATUS_INCOMPATIBLE
        return {"ok": STATUS_OK, "newer": STATUS_CURRENT_DIFFERS}.get(result, STATUS_INCOMPATIBLE)
    current, compatible = api_versions(api)
    if compatible != EXPECTED_COMPATIBLE or not hasattr(api, "query"):
        return STATUS_INCOMPATIBLE
    if current != EXPECTED_CURRENT:
        return STATUS_CURRENT_DIFFERS
    return STATUS_OK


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

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> RoomInfo:
        """Aus gespeicherten Daten."""
        climate = data.get("climate_entity")
        windows = []
        for w in data.get("windows") or ():
            if isinstance(w, Mapping):
                windows.append(
                    {
                        "name": w.get("name"),
                        "kind": w.get("kind"),
                        "contacts": _entities(w.get("contacts")),
                        "covers": _entities(w.get("covers")),
                        "actuators": _entities(w.get("actuators")),
                    }
                )
        return cls(climate_entity=climate if isinstance(climate, str) else None, windows=tuple(windows))


@dataclass
class RoomPropertiesLink:
    """Liest Raumeigenschaften und bietet dort die Knoten an."""

    hass: HomeAssistant
    get_nodes: Callable[[], dict[str, Node]]
    on_change: Callable[[], None]
    api: ModuleType | None = None
    status: str = STATUS_MISSING
    rooms: dict[str, RoomInfo] = field(default_factory=dict)
    # Zuletzt gelesene Raumdaten je Bereich (gespeichert)
    cache: dict[str, RoomInfo] = field(default_factory=dict)
    _unsubs: list[CALLBACK_TYPE] = field(default_factory=list)
    _source_unsub: CALLBACK_TYPE | None = None
    _signal_unsub: CALLBACK_TYPE | None = None
    _store: Store | None = None

    async def async_start(self) -> None:
        """Gespeicherte Raumdaten laden, Version prüfen, Quelle anmelden, Änderungen abonnieren."""
        self._store = Store(self.hass, STORE_VERSION, f"{DOMAIN}.room_properties")
        try:
            stored = await self._store.async_load() or {}
        except Exception:  # kaputte Datei: ohne Speicher weiter
            _LOGGER.debug("Gespeicherte Raumdaten nicht lesbar", exc_info=True)
            stored = {}
        rooms = stored.get("rooms") if isinstance(stored, Mapping) else None
        if isinstance(rooms, Mapping):
            self.cache = {
                area_id: RoomInfo.from_dict(data)
                for area_id, data in rooms.items()
                if isinstance(data, Mapping)
            }
        self._unsubs.append(
            async_dispatcher_connect(self.hass, SIGNAL_CONFIG_ENTRY_CHANGED, self._on_entry_changed)
        )
        self._unsubs.append(async_track_time_interval(self.hass, self._daily_check, WARN_INTERVAL))
        self._connect()
        self.check_version()

    @callback
    def async_stop(self) -> None:
        """Abmelden."""
        self._disconnect()
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    @callback
    def _connect(self) -> None:
        """API laden und, wenn sie passt, Quelle anmelden und Änderungen abonnieren."""
        self.api = load_api()
        self.status = api_status(self.api)
        if self.api is not None and self.usable:
            if hasattr(self.api, "register_source"):
                try:
                    self._source_unsub = self.api.register_source(
                        self.hass, DOMAIN, SOURCE_NAME, self._elements
                    )
                except Exception:
                    _LOGGER.warning("Lüftungsknoten konnten in Raumeigenschaften nicht angemeldet werden")
            signal = getattr(self.api, "SIGNAL_UPDATED", None)
            if signal:
                self._signal_unsub = async_dispatcher_connect(self.hass, signal, self._on_update)
        self.refresh()

    @callback
    def _disconnect(self) -> None:
        if self._source_unsub is not None:
            try:
                self._source_unsub()
            except Exception:
                _LOGGER.debug("Abmelden bei Raumeigenschaften fehlgeschlagen", exc_info=True)
            self._source_unsub = None
        if self._signal_unsub is not None:
            self._signal_unsub()
            self._signal_unsub = None

    @property
    def usable(self) -> bool:
        """Die API darf aufgerufen werden („compatible“ passt)."""
        return self.status in (STATUS_OK, STATUS_CURRENT_DIFFERS)

    @callback
    def nodes_changed(self) -> None:
        """Knoten oder ihre Entitäten haben sich geändert: Raumeigenschaften neu lesen lassen."""
        if self.api is not None and self.usable and hasattr(self.api, "source_changed"):
            try:
                self.api.source_changed(self.hass, DOMAIN)
            except Exception:
                _LOGGER.debug("source_changed fehlgeschlagen", exc_info=True)
        self.refresh()

    @property
    def loaded(self) -> bool:
        """Raumeigenschaften läuft und wird benutzt."""
        if self.api is None or not self.usable:
            return False
        try:
            return bool(self.api.is_loaded(self.hass))
        except Exception:
            return False

    # ---------------------------------------------------------------- Version

    @callback
    def check_version(self) -> None:
        """Bei abweichender API warnen (Log und Reparatur-Hinweis); passt sie, Hinweis entfernen."""
        if self.status in (STATUS_OK, STATUS_MISSING):
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_ID)
            return
        current, compatible = api_versions(self.api) if self.api is not None else (None, None)
        placeholders = {
            "current": str(current),
            "compatible": str(compatible),
            "expected_current": str(EXPECTED_CURRENT),
            "expected_compatible": str(EXPECTED_COMPATIBLE),
        }
        if self.status == STATUS_INCOMPATIBLE:
            _LOGGER.warning(
                "Raumeigenschaften: API nicht kompatibel (compatible %s, erwartet %s); "
                "Lüftungsknoten arbeitet mit den gespeicherten Raumdaten weiter",
                compatible,
                EXPECTED_COMPATIBLE,
            )
        else:
            _LOGGER.warning(
                "Raumeigenschaften: andere API-Version (current %s, erwartet %s); "
                "bitte Lüftungsknoten aktualisieren",
                current,
                EXPECTED_CURRENT,
            )
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_ID,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=f"room_properties_{self.status}",
            translation_placeholders=placeholders,
        )

    @callback
    def _daily_check(self, _now: Any) -> None:
        self.check_version()

    # ---------------------------------------------------------------- lesen

    @callback
    def refresh(self) -> None:
        """Raumdaten für die Bereiche der Knoten neu lesen; ohne nutzbare API die gespeicherten."""
        areas = {n.area_id for n in self.get_nodes().values() if n.area_id}
        rooms: dict[str, RoomInfo] = {}
        loaded = self.loaded
        for area_id in areas:
            if loaded:
                try:
                    rooms[area_id] = self._room(area_id)
                    continue
                except Exception:  # nie wegen Raumeigenschaften ausfallen
                    _LOGGER.debug("Raumeigenschaften für %s nicht lesbar", area_id, exc_info=True)
            if self.status != STATUS_MISSING and area_id in self.cache:
                rooms[area_id] = self.cache[area_id]
        if loaded and any(self.cache.get(a) != r for a, r in rooms.items()):
            self.cache.update(rooms)
            self._save()
        if rooms != self.rooms:
            self.rooms = rooms
            self.on_change()

    @callback
    def _save(self) -> None:
        if self._store is not None:
            self._store.async_delay_save(
                lambda: {"rooms": {a: asdict(r) for a, r in self.cache.items()}}, SAVE_DELAY
            )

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
            self._connect()
            self.check_version()
            return
        self.refresh()

    # ---------------------------------------------------------------- veröffentlichen

    def _elements(self, hass: HomeAssistant) -> list[Any]:
        """Je Knoten ein Element Lüftung (Aufruf durch Raumeigenschaften)."""
        if self.api is None or not self.usable:
            return []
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
