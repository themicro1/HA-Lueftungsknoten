"""Lüfterknoten erkennen und ihre Entitäten zuordnen.

Ein Knoten ist ein ESPHome-Gerät mit den Entitäten der Komponente ``luefterknoten``. Die Entitäten werden über
ihre ``unique_id`` (``<MAC>/<Gerät>/<Typ>/<Name>``) bzw. ihren Originalnamen gefunden, nie über die Entity-ID:
die kann der Nutzer umbenennen.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
import re
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
)
from homeassistant.util import slugify

from .const import (
    DOMAIN,
    HOUSE_SCOPE,
    MIN_FIRMWARE,
    NODE_MANUFACTURER,
    NODE_MODEL,
    ROLE_UNCONFIGURED,
    SETTINGS_FIRMWARE,
)

ESPHOME_DOMAIN = "esphome"
DEFAULT_ZONES = {0: "Unten", 1: "Oben"}  # so nennt die Firmware Zonen ohne Namen

# Schlüssel -> (ESPHome-Typ, Entitätsname in der Firmware)
NODE_ENTITIES: dict[str, tuple[str, str]] = {
    "fan": ("fan", ""),
    "role": ("text_sensor", "Busrolle"),
    "configuration": ("text_sensor", "Konfiguration"),
    "room_logic": ("text_sensor", "Raumlogik"),
    "inputs": ("text_sensor", "Eingänge"),
    "sensors": ("text_sensor", "Sensoren"),
    "state": ("text_sensor", "Zustand"),
    "hostname": ("text_sensor", "Hostname"),
    "defrost_reason": ("text_sensor", "Abtaugrund"),
    "direction_1": ("text_sensor", "Richtung Lüfter 1"),
    "direction_2": ("text_sensor", "Richtung Lüfter 2"),
    "zone": ("select", "Stockwerk"),
    "mode": ("select", "Betriebsart"),
    "humidity_boost": ("select", "Feuchte-Boost"),
    "fog_protection": ("select", "Beschlagschutz"),
    "address": ("number", "Adresse"),
    "floor_strength": ("number", "Stärke Stockwerk"),
    "strength": ("sensor", "Lüfterstärke aktuell"),
    "air_balance": ("sensor", "Luftbilanz Stockwerk"),
    "participants": ("sensor", "Teilnehmer am Bus"),
    "phase_duration": ("sensor", "Phasendauer"),
    "last_phase": ("sensor", "Letzte Phase"),
    "room_temperature": ("sensor", "Raumtemperatur"),
    "room_humidity": ("sensor", "Luftfeuchte"),
    "co2": ("sensor", "CO2"),
    "dew_point": ("sensor", "Taupunkt"),
    "window_edge": ("sensor", "Fenster Randtemperatur"),
    "window_reserve": ("sensor", "Fenster Taupunktreserve"),
    "inside_1": ("sensor", "Lüfter 1 innen"),
    "outside_1": ("sensor", "Lüfter 1 außen"),
    "inside_2": ("sensor", "Lüfter 2 innen"),
    "outside_2": ("sensor", "Lüfter 2 außen"),
    "hrv_1": ("sensor", "WRG Lüfter 1 letzte Phase"),
    "hrv_2": ("sensor", "WRG Lüfter 2 letzte Phase"),
    "hrv_1_day": ("sensor", "WRG Lüfter 1 Tagesmittel"),
    "hrv_2_day": ("sensor", "WRG Lüfter 2 Tagesmittel"),
    "airflow": ("sensor", "Luftstrom"),
    # ab Firmware 2.11.0 statt der Livewerte darüber (die liest reader.py bei Bedarf)
    "phase_mean": ("sensor", "Phasendauer Mittel 10 min"),
    "hrv_1_mean": ("sensor", "WRG Lüfter 1 Mittel 10 min"),
    "hrv_2_mean": ("sensor", "WRG Lüfter 2 Mittel 10 min"),
    "inside_1_min": ("sensor", "Lüfter 1 innen Minimum 10 min"),
    "inside_1_max": ("sensor", "Lüfter 1 innen Maximum 10 min"),
    "outside_1_min": ("sensor", "Lüfter 1 außen Minimum 10 min"),
    "outside_1_max": ("sensor", "Lüfter 1 außen Maximum 10 min"),
    "inside_2_min": ("sensor", "Lüfter 2 innen Minimum 10 min"),
    "inside_2_max": ("sensor", "Lüfter 2 innen Maximum 10 min"),
    "outside_2_min": ("sensor", "Lüfter 2 außen Minimum 10 min"),
    "outside_2_max": ("sensor", "Lüfter 2 außen Maximum 10 min"),
    "thread_signal": ("sensor", "Thread Signal"),
    "thread_link_quality": ("sensor", "Thread Linkqualität"),
    "fan_fault": ("binary_sensor", "Lüfterfehler"),
    "address_conflict": ("binary_sensor", "Adresskonflikt"),
    "frost": ("binary_sensor", "Frost"),
    "defrosting": ("binary_sensor", "Abtauen"),
    "humidity_high": ("binary_sensor", "Feuchte hoch"),
    "window_fog_risk": ("binary_sensor", "Fenster Beschlaggefahr"),
    "window_wet": ("binary_sensor", "Fenster nass"),
    "window_drying": ("binary_sensor", "Fenster trocknen"),
    "boost": ("switch", "Boost"),
}

# Ab Firmware 2.12.0 anderer Typ: gilt, sobald es die Entität gibt (die alte kann verwaist im Register stehen)
NEWER_ENTITIES: dict[str, tuple[str, str]] = {"zone": ("text_sensor", "Zone")}

# ESPHome-Typ -> HA-Domäne
_TYPE_TO_DOMAIN = {"text_sensor": "sensor", "text_info": "text"}

_VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")


def parse_version(text: str | None) -> tuple[int, int, int] | None:
    """Firmwareversion aus "Konfiguration" bzw. sw_version lesen ("2.10.0 · Twin · …")."""
    if not text:
        return None
    if (match := _VERSION_RE.search(text)) is None:
        return None
    return int(match[1]), int(match[2]), int(match[3])


def has_value(state: State | None) -> bool:
    """Zustand vorhanden und nicht unbekannt/nicht verfügbar."""
    return state is not None and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN, "")


@dataclass
class Node:
    """Ein Lüfterknoten (ESPHome-Gerät)."""

    device_id: str  # bei ESPHome
    device_ids: set[str]  # auch das Gerät unter "Lüftungsknoten"; an einem von beiden hängen die Entitäten
    mac: str
    name: str
    esphome_name: str | None
    area_id: str | None
    sw_version: str | None
    entities: dict[str, str] = field(default_factory=dict)
    # im Knoten gespeicherte Einstellungen (ab Firmware 2.12.0), None = nicht gelesen
    settings: dict[str, Any] | None = None

    def entity_id(self, key: str) -> str | None:
        """Entity-ID der Knoten-Entität ``key`` oder None."""
        return self.entities.get(key)

    def state(self, hass: HomeAssistant, key: str) -> State | None:
        """Zustand der Knoten-Entität ``key``."""
        if (entity_id := self.entities.get(key)) is None:
            return None
        return hass.states.get(entity_id)

    def value(self, hass: HomeAssistant, key: str) -> str | None:
        """Zustand als Text, None wenn unbekannt oder nicht verfügbar."""
        state = self.state(hass, key)
        return state.state if has_value(state) else None

    def number(self, hass: HomeAssistant, key: str) -> float | None:
        """Zustand als Zahl oder None."""
        try:
            return float(self.value(hass, key))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None

    def is_on(self, hass: HomeAssistant, key: str) -> bool:
        """Binärsensor/Schalter an."""
        return self.value(hass, key) == "on"

    # ---- abgeleitete Eigenschaften ----

    def available(self, hass: HomeAssistant) -> bool:
        """Knoten ist mit HA verbunden (Busrolle hat einen Wert)."""
        return self.value(hass, "role") is not None

    def role(self, hass: HomeAssistant) -> str | None:
        """Busrolle (Text der Firmware)."""
        return self.value(hass, "role")

    def zone_label(self, hass: HomeAssistant) -> str | None:
        """Name der Zone am Bus; None, wenn der Knoten (noch) an keinem Bus teilnimmt.

        Ohne Adresse zählt die Zone nicht: sie steht dann noch auf der Vorgabe der Firmware.
        """
        if not self.available(hass) or self.unconfigured(hass):
            return None
        if self.settings is not None:
            return zone_label(self.settings)
        if self.has_settings(hass):
            return None  # Einstellungen noch nicht gelesen
        return self.value(hass, "zone")

    def zone_key(self, hass: HomeAssistant) -> str | None:
        """Schlüssel der Zone in unique_ids oder None.

        Ab Firmware 2.12.0 aus der Kennung am Bus, damit Umbenennen nichts an den Entitäten ändert; die
        Zonen 0 und 1 behalten ihre Schlüssel aus der Zeit davor.
        """
        label = self.zone_label(hass)
        if label is None:
            return None
        if self.settings is not None:
            zone = int(self.settings.get("zone", 0))
            label = DEFAULT_ZONES.get(zone, f"Zone {zone}")
        key = slugify(label)
        return f"floor_{key}" if key == HOUSE_SCOPE else key

    def zone_order(self, hass: HomeAssistant) -> int:
        """Platz der Zone: Kennung am Bus bzw. Platz in der Auswahl der Firmware (vor 2.12.0)."""
        if self.settings is not None:
            return int(self.settings.get("zone", 0))
        state = self.state(hass, "zone")
        options = list(state.attributes.get("options") or []) if state else []
        return options.index(state.state) if state and state.state in options else len(options)

    def has_settings(self, hass: HomeAssistant) -> bool:
        """Firmware ab 2.12.0: Einstellungen liegen im Knoten und werden über Aktionen gelesen."""
        return (self.version(hass) or (0,)) >= (parse_version(SETTINGS_FIRMWARE) or ())

    def address(self, hass: HomeAssistant) -> int | None:
        """Adresse am Bus, 0 = nicht eingerichtet."""
        value = self.settings.get("adresse") if self.settings is not None else self.number(hass, "address")
        return None if value is None else int(value)

    def version(self, hass: HomeAssistant) -> tuple[int, int, int] | None:
        """Firmwareversion (aus "Konfiguration", sonst aus dem Geräteregister)."""
        return parse_version(self.value(hass, "configuration")) or parse_version(self.sw_version)

    def version_text(self, hass: HomeAssistant) -> str | None:
        """Firmwareversion als Text."""
        version = self.version(hass)
        return ".".join(str(part) for part in version) if version else None

    def has_room_logic(self) -> bool:
        """Firmware ab 2.10.0 (Entität "Raumlogik" vorhanden)."""
        return "room_logic" in self.entities

    def firmware_ok(self, hass: HomeAssistant) -> bool:
        """Firmware kann die API-Aktionen (ab 2.10.0)."""
        version = self.version(hass)
        if version is not None and version < MIN_FIRMWARE:
            return False
        return self.has_room_logic()

    def service_name(self, hass: HomeAssistant, action: str) -> str | None:
        """Dienstname der ESPHome-Aktion (ohne Domäne).

        Heißt der Knoten nach einem Flash anders, führt Home Assistant seine Aktionen unter dem alten Namen
        weiter, bis der ESPHome-Eintrag neu geladen wird. Beide Namen enden auf die letzten
        sechs Stellen der MAC.
        """
        if not self.esphome_name:
            return None
        name = f"{self.esphome_name.replace('-', '_')}_{action}"
        if hass.services.has_service(ESPHOME_DOMAIN, name):
            return name
        suffix = f"_{self.mac.replace(':', '')[-6:]}_{action}"
        services = hass.services.async_services_for_domain(ESPHOME_DOMAIN)
        return next((service for service in services if service.endswith(suffix)), name)

    def supports(self, hass: HomeAssistant, action: str) -> bool:
        """Knoten kann ``action`` jetzt empfangen (Firmware ≥ 2.10.0, Dienst registriert)."""
        if not self.firmware_ok(hass):
            return False
        service = self.service_name(hass, action)
        return service is not None and hass.services.has_service(ESPHOME_DOMAIN, service)

    def has_own_room_sensor(self, hass: HomeAssistant) -> bool:
        """Knoten misst Raumtemperatur/-feuchte selbst (SHT45/SCD41)."""
        inputs = self.value(hass, "inputs")
        if inputs is not None and "Raum " in inputs:
            # auch "Raum HA (eigener Sensor ausgefallen)", ab Firmware 2.10.2
            return "eigener Sensor" in inputs
        return "room_humidity" in self.entities

    def owns(self, hass: HomeAssistant, entity_id: str | None) -> bool:
        """Entität gehört zum Gerät des Knotens (auch Helfer, die an ihm hängen)."""
        if not entity_id:
            return False
        entry = er.async_get(hass).async_get(entity_id)
        return entry is not None and entry.device_id in self.device_ids

    def unconfigured(self, hass: HomeAssistant) -> bool:
        """Adresse 0: Knoten bleibt still."""
        return self.role(hass) == ROLE_UNCONFIGURED

    def short_name(self) -> str:
        """Knotenbezeichnung ohne MAC-Ende und "Lüftung" (z. B. "D 4")."""
        name = re.sub(r"\s+[0-9a-f]{6}$", "", self.name)
        name = re.sub(r"\s+L(ü|ue)ftung$", "", name, flags=re.IGNORECASE)
        return name or self.name


def _is_node_device(device: dr.DeviceEntry, entries: list[er.RegistryEntry]) -> bool:
    if device.model == NODE_MODEL and device.manufacturer == NODE_MANUFACTURER:
        return True
    # Fallback: Gerät mit der Diagnose-Entität "Busrolle" der Komponente luefterknoten
    return any(_entity_key(entry) == ("text_sensor", "Busrolle") for entry in entries)


def _entity_key(entry: er.RegistryEntry) -> tuple[str, str] | None:
    """(ESPHome-Typ, Name) aus der unique_id ``<MAC>/<Gerät>/<Typ>/<Name>``."""
    if entry.platform != ESPHOME_DOMAIN:
        return None
    parts = entry.unique_id.split("/", 3)
    if len(parts) == 4 and parts[1] == "0":
        return parts[2], parts[3]
    return None


def _map_entities(entries: list[er.RegistryEntry]) -> dict[str, str]:
    by_uid: dict[tuple[str, str], str] = {}
    by_name: dict[tuple[str, str], str] = {}
    for entry in entries:
        if entry.platform != ESPHOME_DOMAIN:
            continue
        if (key := _entity_key(entry)) is not None:
            by_uid[key] = entry.entity_id
        by_name[(entry.domain, entry.original_name or "")] = entry.entity_id
    result: dict[str, str] = {}
    for key, (esp_type, name) in NODE_ENTITIES.items():
        domain = _TYPE_TO_DOMAIN.get(esp_type, esp_type)
        entity_id = by_uid.get((esp_type, name)) or by_name.get((domain, name))
        if entity_id is not None:
            result[key] = entity_id
    for key, uid in NEWER_ENTITIES.items():
        if uid in by_uid:
            result[key] = by_uid[uid]
    return result


def _devices(dev_reg: dr.DeviceRegistry) -> Iterator[dr.DeviceEntry]:
    """Alle Geräte. Neuere HA-Versionen liefern beim Durchlaufen Geräte, ältere (Mapping) deren IDs."""
    for item in dev_reg.devices:
        device = dev_reg.async_get(item) if isinstance(item, str) else item
        if device is not None:
            yield device


def _config_entry_ids(device: dr.DeviceEntry) -> set[str]:
    """Config-Entries des Geräts: in neueren HA-Versionen genau einer, in älteren mehrere möglich."""
    if (entry_id := getattr(device, "config_entry_id", None)) is not None:
        return {entry_id}
    return device.config_entries


def _esphome_name(hass: HomeAssistant, device: dr.DeviceEntry) -> str | None:
    """ESPHome-Knotenname (``esphome: name``) aus dem Config-Entry der ESPHome-Integration."""
    for entry_id in _config_entry_ids(device):
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != ESPHOME_DOMAIN:
            continue
        if name := entry.data.get("device_name"):
            return str(name)
        runtime = getattr(entry, "runtime_data", None)
        info = getattr(runtime, "device_info", None)
        if info is not None and getattr(info, "name", None):
            return str(info.name)
    return None


def discover_nodes(hass: HomeAssistant) -> dict[str, Node]:
    """Alle Lüfterknoten aus Geräte- und Entitätsregister, Schlüssel = MAC (klein, mit ':')."""
    ent_reg = er.async_get(hass)
    nodes: dict[str, Node] = {}
    candidates: list[tuple[str, dr.DeviceEntry]] = []
    own: dict[str, str] = {}  # MAC -> Gerät des Knotens bei dieser Integration
    for device in _devices(dr.async_get(hass)):
        mac = next(
            (value.lower() for conn, value in device.connections if conn == dr.CONNECTION_NETWORK_MAC),
            None,
        )
        if mac is None:
            continue
        if any(identifier[0] == DOMAIN for identifier in device.identifiers):
            own[mac] = device.id
        elif not device.disabled:
            candidates.append((mac, device))
    for mac, device in candidates:
        device_ids = {device.id, own.get(mac, device.id)}
        entries = [
            entry
            for device_id in device_ids
            for entry in er.async_entries_for_device(ent_reg, device_id, include_disabled_entities=True)
        ]
        if not _is_node_device(device, entries):
            continue
        entities = _map_entities([e for e in entries if e.disabled_by is None])
        node = Node(
            device_id=device.id,
            device_ids=device_ids,
            mac=mac,
            name=device.name_by_user or device.name or mac,
            esphome_name=_esphome_name(hass, device),
            area_id=device.area_id,
            sw_version=device.sw_version,
            entities=entities,
        )
        if node.esphome_name is None and (hostname := node.value(hass, "hostname")):
            node.esphome_name = hostname
        nodes[mac] = node
    return nodes


def zone_label(settings: dict[str, Any]) -> str:
    """Name der Zone aus den Einstellungen eines Knotens, wie ihn der Knoten anzeigt."""
    zone = int(settings.get("zone", 0))
    return settings.get("zone_name") or DEFAULT_ZONES.get(zone, f"Zone {zone}")


def floor_overview(hass: HomeAssistant, area_id: str | None) -> dict[str, Any] | None:
    """Stockwerk (Etage) des Bereichs in Home Assistant; hat nichts mit der Zone am Bus zu tun."""
    if area_id is None or (area := ar.async_get(hass).async_get_area(area_id)) is None:
        return None
    if area.floor_id is None or (floor := fr.async_get(hass).async_get_floor(area.floor_id)) is None:
        return None
    return {"id": floor.floor_id, "name": floor.name, "level": floor.level}


def area_name(hass: HomeAssistant, area_id: str | None) -> str | None:
    """Name des Bereichs (nur für die Auswahl der Knoten)."""
    if area_id is None:
        return None
    area = ar.async_get(hass).async_get_area(area_id)
    return area.name if area else None
