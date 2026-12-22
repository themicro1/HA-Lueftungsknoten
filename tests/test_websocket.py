"""Websocket-Übersicht für die Karte."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from .conftest import add_node, setup_integration

MAC_A = "aa:bb:cc:00:00:01"


async def test_overview_and_subscribe(hass: HomeAssistant, hass_ws_client) -> None:
    """Übersicht enthält Stockwerke, Knoten und Entitäten; Abo meldet Änderungen."""
    assert await async_setup_component(hass, "websocket_api", {})
    node = add_node(hass, "x-1-lueftung-000001", MAC_A, room_sensor=True)
    await setup_integration(hass)
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": "lueftungsknoten/overview"})
    msg = await client.receive_json()
    assert msg["success"]
    unten = next(f for f in msg["result"]["floors"] if f["key"] == "unten")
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
    nodes = event["event"]["floors"][0]["nodes"]
    assert "fan_fault" in nodes[0]["warnings"]
