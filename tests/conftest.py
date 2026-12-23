"""Gemeinsame Test-Hilfen: nachgebildete ESPHome-Lüfterknoten (ohne echte ESPHome-Verbindung)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from homeassistant.const import CONF_MAC
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lueftungsknoten.const import (
    CONF_OUTDOOR_HUMIDITY,
    CONF_OUTDOOR_TEMPERATURE,
    DOMAIN,
)
from custom_components.lueftungsknoten.node import discover_nodes


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Custom Integrations in allen Tests laden."""
    return


# (ESPHome-Typ, Name, Domäne, Anfangszustand)
BASE_ENTITIES = [
    ("text_sensor", "Busrolle", "sensor", "Koordinator"),
    ("text_sensor", "Konfiguration", "sensor", "2.10.0 · Twin · Spannung 7,5–15,2 V"),
    ("text_sensor", "Hostname", "sensor", None),
    ("text_sensor", "Zustand", "sensor", "Wechselbetrieb"),
    ("select", "Stockwerk", "select", "Unten"),
    ("number", "Adresse", "number", "1"),
    ("sensor", "Lüfterstärke aktuell", "sensor", "40"),
    ("sensor", "Luftbilanz Stockwerk", "sensor", "3"),
    ("sensor", "Teilnehmer am Bus", "sensor", "2"),
    ("number", "Stärke Stockwerk", "number", "40"),
    ("binary_sensor", "Lüfterfehler", "binary_sensor", "off"),
    ("binary_sensor", "Adresskonflikt", "binary_sensor", "off"),
    ("sensor", "Thread Linkqualität", "sensor", "3"),
    ("sensor", "Thread Signal", "sensor", "-60"),
]
LOGIC_ENTITIES = [
    ("text_sensor", "Raumlogik", "sensor", "bereit"),
    ("text_sensor", "Eingänge", "sensor", "Außen HA · Taupunkt außen HA · Raum fehlt"),
]
ROOM_SENSOR = [
    ("sensor", "Raumtemperatur", "sensor", "21.5"),
    ("sensor", "Luftfeuchte", "sensor", "55"),
    ("sensor", "Fenster Randtemperatur", "sensor", "11.6"),
    ("sensor", "Lüfter 1 innen", "sensor", "20.8"),
    ("sensor", "Lüfter 1 außen", "sensor", "5.2"),
]


@dataclass
class FakeNode:
    """Ein nachgebildeter Knoten."""

    name: str  # ESPHome-Name, z. B. "x-1-lueftung-aa0001"
    mac: str
    device_id: str
    entity_ids: dict[str, str]
    calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def eid(self, name: str) -> str:
        """Entity-ID zur Firmware-Entität ``name``."""
        return self.entity_ids[name]


def add_node(
    hass: HomeAssistant,
    esphome_name: str,
    mac: str,
    *,
    role: str = "Koordinator",
    zone: str = "Unten",
    version: str = "2.10.0",
    room_sensor: bool = False,
    area_id: str | None = None,
    register_services: bool = True,
    inputs: str | None = None,
) -> FakeNode:
    """Knoten wie die ESPHome-Integration ihn anlegt: Gerät, Entitäten (unique_id) und Dienste."""
    esp_entry = MockConfigEntry(domain="esphome", data={"device_name": esphome_name}, unique_id=mac)
    esp_entry.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    device = dev_reg.async_get_or_create(
        config_entry_id=esp_entry.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, mac.lower())},
        manufacturer="eigenbau",
        model="luefterknoten",
        name=esphome_name.replace("-", " ").upper(),
        sw_version=f"{version} (ESPHome 2026.11.2)",
    )
    if area_id:
        dev_reg.async_update_device(device.id, area_id=area_id)
    entities = list(BASE_ENTITIES)
    if tuple(int(p) for p in version.split(".")) >= (2, 10, 0):
        entities += LOGIC_ENTITIES
    if room_sensor:
        entities += ROOM_SENSOR
    slug = esphome_name.replace("-", "_")
    node = FakeNode(esphome_name, mac, device.id, {})
    for esp_type, name, domain, initial in entities:
        value = initial
        # Entity-IDs absichtlich "umbenannt": die Integration darf sie nicht ableiten
        object_id = f"renamed_{slug}_{len(node.entity_ids)}"
        entry = ent_reg.async_get_or_create(
            domain,
            "esphome",
            f"{mac.upper()}/0/{esp_type}/{name}",
            suggested_object_id=object_id,
            config_entry=esp_entry,
            device_id=device.id,
            original_name=name,
        )
        node.entity_ids[name] = entry.entity_id
        if name == "Busrolle":
            value = role
        elif name == "Stockwerk":
            value = zone
        elif name == "Hostname":
            value = esphome_name
        elif name == "Konfiguration":
            value = f"{version} · Twin"
        elif name == "Eingänge" and inputs is not None:
            value = inputs
        elif name == "Eingänge" and room_sensor:
            value = "Außen HA · Taupunkt außen HA · Raum eigener Sensor · Anwesenheit unbekannt"
        if value is not None:
            hass.states.async_set(entry.entity_id, value)

    if register_services:
        for action in ("aussenluft", "raumwerte", "anwesenheit"):
            register_node_service(hass, node, action)
    return node


def register_node_service(hass: HomeAssistant, node: FakeNode, action: str) -> None:
    """Dienst ``esphome.<knoten>_<aktion>`` registrieren; Aufrufe landen in ``node.calls``."""

    async def handler(call: ServiceCall) -> None:
        node.calls.append((action, dict(call.data)))

    hass.services.async_register("esphome", f"{node.name.replace('-', '_')}_{action}", handler)


def calls_of(node: FakeNode, action: str) -> list[dict[str, Any]]:
    """Gesendete Werte einer Aktion."""
    return [data for name, data in node.calls if name == action]


def node_entry(hass: HomeAssistant, mac: str) -> MockConfigEntry:
    """Eintrag eines hinzugefügten Knotens."""
    return hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, mac)


async def setup_integration(
    hass: HomeAssistant,
    *,
    outdoor_temperature: str | None = "sensor.outdoor_t",
    outdoor_humidity: str | None = "sensor.outdoor_rh",
    nodes: dict[str, Any] | None = None,
    add_nodes: bool = True,
) -> MockConfigEntry:
    """Haus einrichten; ``add_nodes``: alle vorhandenen Knoten sind schon hinzugefügt (Optionen ``nodes``)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DOMAIN,
        title="Lüftungsknoten",
        data={},
        options={
            CONF_OUTDOOR_TEMPERATURE: outdoor_temperature,
            CONF_OUTDOOR_HUMIDITY: outdoor_humidity,
        },
    )
    entry.add_to_hass(hass)
    for mac, node in discover_nodes(hass).items() if add_nodes else ():
        MockConfigEntry(
            domain=DOMAIN,
            unique_id=mac,
            title=node.name,
            data={CONF_MAC: mac},
            options=(nodes or {}).get(mac, {}),
        ).add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
