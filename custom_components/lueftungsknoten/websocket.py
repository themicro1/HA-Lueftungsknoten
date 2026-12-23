"""Websocket-Befehle für die Lovelace-Karte."""

from __future__ import annotations

from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
import voluptuous as vol

from .const import DOMAIN
from .entries import loaded_hub
from .reader import PARTS, ReadError


def _own_entities(hass: HomeAssistant, entry_id: str) -> dict[str, str]:
    """Eigene Entitäten der Integration: Schlüssel "<bereich>_<key>" -> Entity-ID."""
    result: dict[str, str] = {}
    for entry in er.async_entries_for_config_entry(er.async_get(hass), entry_id):
        prefix = f"{entry_id}_"
        if entry.unique_id.startswith(prefix):
            result[entry.unique_id[len(prefix) :]] = entry.entity_id
    return result


def build_overview(hass: HomeAssistant) -> dict[str, Any] | None:
    """Übersicht für die Karte (None ohne eingerichtete Integration)."""
    hub = loaded_hub(hass)
    if hub is None:
        return None
    data = hub.overview()
    own = _own_entities(hass, hub.entry.entry_id)
    data["entities"] = {"warning": own.get("house_warning"), "nodes_online": own.get("house_nodes_online")}
    for zone in data["zones"]:
        zone["entities"] = {
            key: own.get(f"{zone['key']}_{key}")
            for key in ("coordinator", "air_balance", "participants", "floor_strength", "bus_problem")
        }
    return data


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Befehle registrieren."""
    websocket_api.async_register_command(hass, ws_overview)
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_live)
    websocket_api.async_register_command(hass, ws_history)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/overview"})
@callback
def ws_overview(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Einmalige Übersicht."""
    data = build_overview(hass)
    if data is None:
        connection.send_error(msg["id"], "not_loaded", "Integration Lüftungsknoten ist nicht eingerichtet")
        return
    connection.send_result(msg["id"], data)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Übersicht abonnieren: sendet sie neu, sobald sich etwas daran ändert."""
    hub = loaded_hub(hass)
    if hub is None:
        connection.send_error(msg["id"], "not_loaded", "Integration Lüftungsknoten ist nicht eingerichtet")
        return
    last: dict[str, Any] = {}

    @callback
    def forward() -> None:
        data = build_overview(hass)
        if data is None or data == last.get("data"):
            return
        last["data"] = data
        connection.send_message(websocket_api.event_message(msg["id"], data))

    connection.subscriptions[msg["id"]] = hub.async_add_listener(forward)
    connection.send_result(msg["id"])
    forward()


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/live", vol.Required("mac"): str})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_live(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Livewerte eines Knotens lesen (Diagnose, nur für Administratoren)."""
    hub = loaded_hub(hass)
    node = hub.nodes.get(msg["mac"]) if hub else None
    if node is None:
        connection.send_error(msg["id"], "not_found", "Knoten nicht gefunden")
        return
    try:
        values = await hub.reader.async_live(node)
    except ReadError as err:
        connection.send_error(msg["id"], "read_failed", str(err))
        return
    connection.send_result(msg["id"], values)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/history",
        vol.Required("mac"): str,
        vol.Required("part"): vol.In(list(PARTS)),
        vol.Optional("stand"): str,
        vol.Optional("after"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_history(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Diagnosepuffer eines Knotens lesen: Verlauf, Phasen oder Funk (nur für Administratoren)."""
    hub = loaded_hub(hass)
    node = hub.nodes.get(msg["mac"]) if hub else None
    if node is None:
        connection.send_error(msg["id"], "not_found", "Knoten nicht gefunden")
        return
    try:
        result = await hub.reader.async_recent(node, msg["part"], msg.get("stand"), msg.get("after"))
    except ReadError as err:
        connection.send_error(msg["id"], "read_failed", str(err))
        return
    connection.send_result(msg["id"], result)


__all__ = ["async_register_websocket", "build_overview"]
