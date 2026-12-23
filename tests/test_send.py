"""Senden der fehlenden Werte."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.lueftungsknoten.const import (
    CONF_PRESENCE,
    CONF_ROOM_HUMIDITY,
    CONF_ROOM_TEMPERATURE,
)

from .conftest import add_node, calls_of, register_node_service, setup_integration

MAC_A = "aa:bb:cc:00:00:01"
MAC_B = "aa:bb:cc:00:00:02"
MAC_C = "aa:bb:cc:00:00:03"


async def test_outdoor_only_to_coordinators(hass: HomeAssistant) -> None:
    """Außenluft nur an Koordinator/Allein, nicht an Teilnehmer."""
    hass.states.async_set("sensor.outdoor_t", "3.46")
    hass.states.async_set("sensor.outdoor_rh", "81")
    coord = add_node(hass, "x-1-lueftung-000001", MAC_A, role="Koordinator")
    member = add_node(hass, "x-2-lueftung-000002", MAC_B, role="Teilnehmer")
    alone = add_node(hass, "x-3-lueftung-000003", MAC_C, role="Allein (Notbetrieb)", zone="Oben")
    await setup_integration(hass)

    assert calls_of(coord, "aussenluft") == [{"temperatur": 3.46, "feuchte": 81.0}]
    assert calls_of(alone, "aussenluft") == [{"temperatur": 3.46, "feuchte": 81.0}]
    assert calls_of(member, "aussenluft") == []


async def test_unknown_outdoor_sends_minus_999(hass: HomeAssistant) -> None:
    """Fehlende Werte = -999."""
    hass.states.async_set("sensor.outdoor_t", "unavailable")
    coord = add_node(hass, "x-1-lueftung-000001", MAC_A)
    await setup_integration(hass)
    assert calls_of(coord, "aussenluft") == [{"temperatur": -999.0, "feuchte": -999.0}]


async def test_old_firmware_not_contacted(hass: HomeAssistant) -> None:
    """Knoten unter 2.10.0 werden nicht angeschrieben, auch wenn ein Dienst existiert."""
    hass.states.async_set("sensor.outdoor_t", "5")
    hass.states.async_set("sensor.outdoor_rh", "70")
    old = add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.9.3")
    entry = await setup_integration(hass)
    assert old.calls == []
    hub = entry.runtime_data
    assert MAC_A in hub.nodes
    assert hub.node_warnings(hub.nodes[MAC_A]) == ["firmware_old"]
    assert not hub.has_problem()


async def test_role_change_redirects_outdoor(hass: HomeAssistant) -> None:
    """Koordinator wechselt: der neue bekommt sofort die Außenluft, der alte nicht mehr."""
    hass.states.async_set("sensor.outdoor_t", "5")
    hass.states.async_set("sensor.outdoor_rh", "70")
    a = add_node(hass, "x-1-lueftung-000001", MAC_A, role="Koordinator")
    b = add_node(hass, "x-2-lueftung-000002", MAC_B, role="Teilnehmer")
    await setup_integration(hass)
    assert len(calls_of(a, "aussenluft")) == 1
    assert calls_of(b, "aussenluft") == []

    hass.states.async_set(a.eid("Busrolle"), "unavailable")
    hass.states.async_set(b.eid("Busrolle"), "Koordinator")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert calls_of(b, "aussenluft") == [{"temperatur": 5.0, "feuchte": 70.0}]
    assert len(calls_of(a, "aussenluft")) == 1


async def test_periodic_resend(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Alle 5 min auch unveränderte Werte."""
    hass.states.async_set("sensor.outdoor_t", "5")
    hass.states.async_set("sensor.outdoor_rh", "70")
    a = add_node(hass, "x-1-lueftung-000001", MAC_A)
    await setup_integration(hass)
    freezer.tick(timedelta(minutes=5, seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls_of(a, "aussenluft")) == 2


async def test_change_threshold(hass: HomeAssistant) -> None:
    """Kleine Änderungen warten auf das Raster, große gehen sofort raus."""
    hass.states.async_set("sensor.outdoor_t", "5.0")
    hass.states.async_set("sensor.outdoor_rh", "70")
    a = add_node(hass, "x-1-lueftung-000001", MAC_A)
    await setup_integration(hass)
    assert len(calls_of(a, "aussenluft")) == 1

    hass.states.async_set("sensor.outdoor_t", "5.1")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert len(calls_of(a, "aussenluft")) == 1

    hass.states.async_set("sensor.outdoor_t", "4.5")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=62))
    await hass.async_block_till_done()
    assert calls_of(a, "aussenluft")[-1] == {"temperatur": 4.5, "feuchte": 70.0}


async def test_room_values_to_all_nodes(hass: HomeAssistant) -> None:
    """Raumwerte an jeden Knoten mit Quelle, auch mit eigenem SHT45/SCD41 (die Firmware entscheidet)."""
    hass.states.async_set("sensor.thermo_t", "20.4")
    hass.states.async_set("sensor.thermo_rh", "48")
    plain = add_node(hass, "x-1-lueftung-000001", MAC_A, role="Teilnehmer")
    own = add_node(hass, "x-2-lueftung-000002", MAC_B, role="Koordinator", room_sensor=True)
    source = {CONF_ROOM_TEMPERATURE: "sensor.thermo_t", CONF_ROOM_HUMIDITY: "sensor.thermo_rh"}
    await setup_integration(hass, nodes={MAC_A: source, MAC_B: source})
    assert calls_of(plain, "raumwerte") == [{"temperatur": 20.4, "feuchte": 48.0}]
    assert calls_of(own, "raumwerte") == [{"temperatur": 20.4, "feuchte": 48.0}]


async def test_node_never_gets_its_own_values(hass: HomeAssistant) -> None:
    """Der eigene Sensor des Knotens ist kein Ersatz für sich selbst."""
    node = add_node(hass, "x-1-lueftung-000001", MAC_A, room_sensor=True)
    source = {CONF_ROOM_TEMPERATURE: node.eid("Raumtemperatur"), CONF_ROOM_HUMIDITY: node.eid("Luftfeuchte")}
    await setup_integration(hass, nodes={MAC_A: source})
    assert calls_of(node, "raumwerte") == []


async def test_failed_own_sensor_still_counts_as_own(hass: HomeAssistant) -> None:
    """Meldet die Firmware den Ausfall, bleibt es ein Knoten mit eigenem Raumsensor."""
    text = "Außen HA · Taupunkt außen HA · Raum HA (eigener Sensor ausgefallen) · Anwesenheit nein"
    add_node(hass, "x-1-lueftung-000001", MAC_A, room_sensor=True, inputs=text)
    add_node(hass, "x-2-lueftung-000002", MAC_B, inputs=text.replace(" (eigener Sensor ausgefallen)", ""))
    entry = await setup_integration(hass)
    nodes = entry.runtime_data.nodes
    assert nodes[MAC_A].has_own_room_sensor(hass)
    assert not nodes[MAC_B].has_own_room_sensor(hass)


async def test_presence_any_on(hass: HomeAssistant) -> None:
    """Eine Quelle an = da; Änderung geht sofort raus; alles unbekannt = nicht senden."""
    hass.states.async_set("light.a", "off")
    hass.states.async_set("light.b", "off")
    node = add_node(hass, "x-1-lueftung-000001", MAC_A, room_sensor=True)
    await setup_integration(hass, nodes={MAC_A: {CONF_PRESENCE: ["light.a", "light.b"]}})
    assert calls_of(node, "anwesenheit") == [{"anwesend": False}]

    hass.states.async_set("light.b", "on")
    await hass.async_block_till_done()
    assert calls_of(node, "anwesenheit")[-1] == {"anwesend": True}

    hass.states.async_set("light.a", "unavailable")
    hass.states.async_set("light.b", "unavailable")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
    await hass.async_block_till_done()
    assert calls_of(node, "anwesenheit")[-1] == {"anwesend": True}


async def test_service_appears_after_update(hass: HomeAssistant) -> None:
    """Nach OTA auf 2.10.0 registriert ESPHome die Dienste: Knoten wird sofort angeschrieben."""
    hass.states.async_set("sensor.outdoor_t", "5")
    hass.states.async_set("sensor.outdoor_rh", "70")
    node = add_node(hass, "x-1-lueftung-000001", MAC_A, register_services=False)
    await setup_integration(hass)
    assert node.calls == []

    register_node_service(hass, node, "aussenluft")
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()
    assert calls_of(node, "aussenluft") == [{"temperatur": 5.0, "feuchte": 70.0}]


async def test_renamed_node_keeps_old_service_names(hass: HomeAssistant) -> None:
    """Nach dem Umbenennen gelten die alten Dienstnamen, bis ESPHome die neuen anmeldet."""
    hass.states.async_set("sensor.outdoor_t", "5")
    hass.states.async_set("sensor.outdoor_rh", "70")
    node = add_node(hass, "x-1-lueftung-000001", MAC_A)
    other = add_node(hass, "x-2-lueftung-000002", MAC_B, role="Teilnehmer")
    entry = next(e for e in hass.config_entries.async_entries("esphome") if e.unique_id == MAC_A)
    hass.config_entries.async_update_entry(entry, data={"device_name": "lueftung-000001"})
    integration = await setup_integration(hass)
    assert calls_of(node, "aussenluft") == [{"temperatur": 5.0, "feuchte": 70.0}]
    assert calls_of(other, "aussenluft") == []

    hub_node = integration.runtime_data.nodes[MAC_A]
    assert hub_node.service_name(hass, "aussenluft") == "x_1_lueftung_000001_aussenluft"
    node.name = "lueftung-000001"
    register_node_service(hass, node, "aussenluft")
    assert hub_node.service_name(hass, "aussenluft") == "lueftung_000001_aussenluft"
