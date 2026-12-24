"""Eigene Entitäten, Warnungen, Diagnose."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lueftungsknoten import async_remove_config_entry_device
from custom_components.lueftungsknoten.diagnostics import async_get_config_entry_diagnostics

from .conftest import add_node, setup_integration

MAC_A = "aa:bb:cc:00:00:01"
MAC_B = "aa:bb:cc:00:00:02"


def _eid(hass: HomeAssistant, entry_id: str, key: str) -> str:
    domain = "binary_sensor" if key.endswith(("warning", "conflict", "problem")) else "sensor"
    entity_id = er.async_get(hass).async_get_entity_id(domain, "lueftungsknoten", f"{entry_id}_{key}")
    assert entity_id, key
    return entity_id


async def test_zone_entities(hass: HomeAssistant) -> None:
    """Zone: Koordinator, Luftbilanz, Teilnehmer; Oben ohne Knoten gibt es nicht."""
    add_node(hass, "x-1-lueftung-000001", MAC_A, role="Koordinator")
    add_node(hass, "x-2-lueftung-000002", MAC_B, role="Teilnehmer")
    entry = await setup_integration(hass)

    assert hass.states.get(_eid(hass, entry.entry_id, "unten_coordinator")).state == "X 1 LUEFTUNG 000001"
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_air_balance")).state == "3.0"
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_participants")).state == "2.0"
    assert _zone_devices(hass, entry.entry_id) == {"Ventilation zone Unten"}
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
    codes = {(w.get("knoten") or w.get("zone"), w["warnung"]) for w in warning.attributes["warnungen"]}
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
    assert diag["zonen"]["unten"]["koordinator"] == MAC_A


async def test_unload(hass: HomeAssistant) -> None:
    """Entladen ohne Fehler."""
    add_node(hass, "x-1-lueftung-000001", MAC_A)
    entry = await setup_integration(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)


def _zone_devices(hass: HomeAssistant, entry_id: str) -> set[str]:
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry_id)
    return {d.name for d in devices if d.model == "Bus"}


async def test_single_zone(hass: HomeAssistant) -> None:
    """Nur eine Zone: nur diese wird angelegt, auch wenn die Firmware mehr zur Auswahl hat."""
    add_node(hass, "x-1-lueftung-000001", MAC_A, zone="Oben")
    entry = await setup_integration(hass)
    assert _zone_devices(hass, entry.entry_id) == {"Ventilation zone Oben"}
    assert [f["key"] for f in entry.runtime_data.overview()["zones"]] == ["oben"]


async def test_many_zones_in_firmware_order(hass: HomeAssistant) -> None:
    """Beliebig viele Zonen mit beliebigen Namen, sortiert wie in der Auswahl der Firmware."""
    options = ["Unten", "Oben", "Dach", "Anbau 2", "House"]
    for i, zone in enumerate(reversed(options)):
        node = add_node(hass, f"x-{i}-lueftung-00000{i}", f"aa:bb:cc:00:00:0{i}", zone=zone)
        hass.states.async_set(node.eid("Stockwerk"), zone, {"options": options})
    entry = await setup_integration(hass)
    zones = entry.runtime_data.overview()["zones"]
    assert [f["name"] for f in zones] == options
    assert [f["key"] for f in zones] == ["unten", "oben", "dach", "anbau_2", "floor_house"]
    assert _zone_devices(hass, entry.entry_id) == {f"Ventilation zone {name}" for name in options}
    assert hass.states.get(_eid(hass, entry.entry_id, "anbau_2_bus_problem")).state == "off"


async def test_zone_appears_later(hass: HomeAssistant) -> None:
    """Knoten verbindet sich erst später bzw. wechselt die Zone: neues Gerät ohne Neustart."""
    a = add_node(hass, "x-1-lueftung-000001", MAC_A)
    hass.states.async_set(a.eid("Busrolle"), "unavailable")
    hass.states.async_set(a.eid("Stockwerk"), "unavailable")
    entry = await setup_integration(hass)
    assert _zone_devices(hass, entry.entry_id) == set()

    hass.states.async_set(a.eid("Stockwerk"), "Unten")
    hass.states.async_set(a.eid("Busrolle"), "Koordinator")
    await hass.async_block_till_done()
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_coordinator")).state == "X 1 LUEFTUNG 000001"

    hass.states.async_set(a.eid("Stockwerk"), "Dach")
    await hass.async_block_till_done()
    assert hass.states.get(_eid(hass, entry.entry_id, "dach_coordinator")).state == "X 1 LUEFTUNG 000001"
    # Die alte Zone bleibt stehen (nichts wird von selbst gelöscht), ist aber nicht verfügbar
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_coordinator")).state == "unavailable"


async def test_unconfigured_node_creates_no_zone(hass: HomeAssistant) -> None:
    """Ohne Adresse steht die Zone noch auf der Vorgabe: kein Gerät, Knoten ohne Zone."""
    add_node(hass, "x-1-lueftung-000001", MAC_A, role="Nicht konfiguriert")
    entry = await setup_integration(hass)
    assert _zone_devices(hass, entry.entry_id) == set()
    overview = entry.runtime_data.overview()
    assert overview["zones"] == []
    assert overview["unassigned"][0]["warnings"] == ["unconfigured"]


async def test_remove_zone_device(hass: HomeAssistant) -> None:
    """Leere Zone lässt sich löschen und entsteht neu, sobald dort wieder ein Knoten arbeitet."""
    a = add_node(hass, "x-1-lueftung-000001", MAC_A)
    entry = await setup_integration(hass)
    dev_reg = dr.async_get(hass)

    def device(scope: str) -> dr.DeviceEntry | None:
        identifier = ("lueftungsknoten", f"{entry.entry_id}_{scope}")
        devices = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
        return next((d for d in devices if identifier in d.identifiers), None)

    assert not await async_remove_config_entry_device(hass, entry, device("unten"))
    assert not await async_remove_config_entry_device(hass, entry, device("house"))

    hass.states.async_set(a.eid("Stockwerk"), "Oben")
    await hass.async_block_till_done()
    assert await async_remove_config_entry_device(hass, entry, device("unten"))
    dev_reg.async_remove_device(device("unten").id)
    await hass.async_block_till_done()
    assert device("unten") is None

    hass.states.async_set(a.eid("Stockwerk"), "Unten")
    await hass.async_block_till_done()
    assert device("unten") is not None
    assert hass.states.get(_eid(hass, entry.entry_id, "unten_coordinator")).state == "X 1 LUEFTUNG 000001"


async def test_existing_zone_entities_survive_update(hass: HomeAssistant) -> None:
    """Entitäten aus 0.2.0 (gleiche unique_id) behalten ihre Entity-ID."""
    add_node(hass, "x-1-lueftung-000001", MAC_A)
    entry = MockConfigEntry(domain="lueftungsknoten", unique_id="lueftungsknoten", options={"nodes": {}})
    entry.add_to_hass(hass)
    old = er.async_get(hass).async_get_or_create(
        "sensor",
        "lueftungsknoten",
        f"{entry.entry_id}_unten_coordinator",
        suggested_object_id="mein_koordinator",
        config_entry=entry,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    # Übernahme der Knoten aus 0.7 läuft im Hintergrund und lädt das Haus danach neu
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(old.entity_id).state == "X 1 LUEFTUNG 000001"


async def test_zone_linked_to_house_without_deprecations(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """Zone hängt am Gerät Haus; HA meldet keine veralteten Aufrufe der Integration."""
    add_node(hass, "x-1-lueftung-000001", MAC_A)
    entry = await setup_integration(hass)
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    house = dev_reg.async_get(ent_reg.async_get(_eid(hass, entry.entry_id, "house_nodes_online")).device_id)
    zone = dev_reg.async_get(ent_reg.async_get(_eid(hass, entry.entry_id, "unten_coordinator")).device_id)
    assert house.name == "Ventilation"
    assert zone.via_device_id == house.id
    reports = [r.getMessage() for r in caplog.records if "Detected that custom integration" in r.getMessage()]
    assert reports == []
