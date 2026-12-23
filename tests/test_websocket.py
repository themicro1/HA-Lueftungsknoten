"""Websocket-Übersicht für die Karte."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, floor_registry as fr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from .conftest import add_node, setup_integration

MAC_A = "aa:bb:cc:00:00:01"


async def test_overview_and_subscribe(hass: HomeAssistant, hass_ws_client) -> None:
    """Übersicht enthält Zonen, Knoten und Entitäten; Abo meldet Änderungen."""
    assert await async_setup_component(hass, "websocket_api", {})
    node = add_node(hass, "x-1-lueftung-000001", MAC_A, room_sensor=True)
    await setup_integration(hass)
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": "lueftungsknoten/overview"})
    msg = await client.receive_json()
    assert msg["success"]
    unten = next(f for f in msg["result"]["zones"] if f["key"] == "unten")
    assert unten["coordinator"] == MAC_A
    assert unten["entities"]["air_balance"].startswith("sensor.")
    entry = unten["nodes"][0]
    assert entry["short_name"] == "X 1"
    assert entry["entities"]["role"] == node.eid("Busrolle")
    assert entry["own_room_sensor"] is True
    # Werte für den Luftweg; fehlende Entitäten (zweiter Lüfter) fehlen auch hier
    assert entry["entities"]["window_edge"] == node.eid("Fenster Randtemperatur")
    assert entry["entities"]["inside_1"] == node.eid("Lüfter 1 innen")
    assert entry["entities"]["outside_1"] == node.eid("Lüfter 1 außen")
    assert "inside_2" not in entry["entities"]
    assert set(msg["result"]["outdoor"]) == {"temperature", "humidity"}
    assert msg["result"]["entities"]["warning"].startswith("binary_sensor.")

    await client.send_json_auto_id({"type": "lueftungsknoten/subscribe"})
    assert (await client.receive_json())["success"]
    first = await client.receive_json()
    assert first["type"] == "event"

    hass.states.async_set(node.eid("Lüfterfehler"), "on")
    await hass.async_block_till_done()
    event = await client.receive_json()
    nodes = event["event"]["zones"][0]["nodes"]
    assert "fan_fault" in nodes[0]["warnings"]


async def test_floor_from_home_assistant(hass: HomeAssistant) -> None:
    """Stockwerk kommt aus dem Bereich des Geräts und folgt Änderungen; die Zone bleibt davon unberührt."""
    area = ar.async_get(hass).async_create("Raum")
    add_node(hass, "x-1-lueftung-000001", MAC_A, area_id=area.id)
    entry = await setup_integration(hass)
    node = entry.runtime_data.overview()["zones"][0]["nodes"][0]
    assert (node["zone"], node["floor"]) == ("unten", None)

    updates: list[None] = []
    entry.runtime_data.async_add_listener(lambda: updates.append(None))
    floor = fr.async_get(hass).async_create("Dachgeschoss", level=2)
    ar.async_get(hass).async_update(area.id, floor_id=floor.floor_id)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=30))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert updates
    node = entry.runtime_data.overview()["zones"][0]["nodes"][0]
    assert node["zone"] == "unten"
    assert node["floor"] == {"id": floor.floor_id, "name": "Dachgeschoss", "level": 2}
