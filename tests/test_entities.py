"""Eigene Entitäten, Warnungen, Diagnose."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.lueftungsknoten.diagnostics import async_get_config_entry_diagnostics

from .conftest import add_node, setup_integration

MAC_A = "aa:bb:cc:00:00:01"
MAC_B = "aa:bb:cc:00:00:02"


def _eid(hass: HomeAssistant, entry_id: str, key: str) -> str:
    domain = "binary_sensor" if key.endswith(("warning", "conflict", "problem")) else "sensor"
    entity_id = er.async_get(hass).async_get_entity_id(domain, "lueftungsknoten", f"{entry_id}_{key}")
    assert entity_id, key
    return entity_id


async def test_floor_entities(hass: HomeAssistant) -> None:
    """Stockwerk: Koordinator, Luftbilanz, Teilnehmer; Oben ohne Knoten nicht verfügbar."""
    add_node(hass, "x-1-lueftung-000001", MAC_A, role="Koordinator")
    add_node(hass, "x-2-lueftung-000002", MAC_B, role="Teilnehmer")
    entry = await setup_integration(hass)

    assert hass.states.get(_eid(hass, entry.entry_id, "unten_coordinator")).state == "X 1 LUEFTUNG 000001"
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_air_balance")).state == "3.0"
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_participants")).state == "2.0"
    assert hass.states.get(_eid(hass, entry.entry_id, "oben_coordinator")).state == "unavailable"
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_bus_problem")).state == "off"
    assert hass.states.get(_eid(hass, entry.entry_id, "house_nodes_online")).state == "2"
    assert hass.states.get(_eid(hass, entry.entry_id, "house_warning")).state == "off"


async def test_warnings(hass: HomeAssistant) -> None:
    """Lüfterfehler, Adresskonflikt, veraltete Eingänge, schwaches Thread, zwei Koordinatoren."""
    a = add_node(hass, "x-1-lueftung-000001", MAC_A, role="Koordinator")
    b = add_node(
        hass,
        "x-2-lueftung-000002",
        MAC_B,
        role="Koordinator",
        inputs="Außen zu alt · Taupunkt außen zu alt · Raum eigener Sensor · Anwesenheit unbekannt",
    )
    entry = await setup_integration(hass)
    hass.states.async_set(a.eid("Lüfterfehler"), "on")
    hass.states.async_set(a.eid("Adresskonflikt"), "on")
    hass.states.async_set(b.eid("Thread Linkqualität"), "1")
    await hass.async_block_till_done()

    warning = hass.states.get(_eid(hass, entry.entry_id, "house_warning"))
    assert warning.state == "on"
    codes = {(w.get("knoten") or w.get("stockwerk"), w["warnung"]) for w in warning.attributes["warnungen"]}
    assert ("Unten", "multiple_coordinators") in codes
    assert ("X 1 LUEFTUNG 000001", "fan_fault") in codes
    assert ("X 1 LUEFTUNG 000001", "address_conflict") in codes
    assert ("X 2 LUEFTUNG 000002", "inputs_stale") in codes
    assert ("X 2 LUEFTUNG 000002", "thread_weak") in codes
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_address_conflict")).state == "on"
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_bus_problem")).state == "on"


async def test_diagnostics(hass: HomeAssistant) -> None:
    """Diagnose enthält Rollen, Eingänge und gesendete Werte."""
    hass.states.async_set("sensor.outdoor_t", "5")
    hass.states.async_set("sensor.outdoor_rh", "70")
    add_node(hass, "x-1-lueftung-000001", MAC_A)
    entry = await setup_integration(hass)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    node = diag["knoten"][0]
    assert node["busrolle"] == "Koordinator"
    assert node["version"] == "2.10.0"
    assert node["gesendet"]["aussenluft"]["werte"] == {"temperatur": 5.0, "feuchte": 70.0}
    assert diag["stockwerke"]["unten"]["koordinator"] == MAC_A


async def test_unload(hass: HomeAssistant) -> None:
    """Entladen ohne Fehler."""
    add_node(hass, "x-1-lueftung-000001", MAC_A)
    entry = await setup_integration(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
