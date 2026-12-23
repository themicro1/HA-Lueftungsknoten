"""Diagnose-Download: Knoten, Rollen, Eingänge, gesendete Werte, Diagnosepuffer der Knoten."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant

from .const import ACTION_CONFIG, ACTION_DIAGNOSE
from .hub import node_options

if TYPE_CHECKING:
    from . import LueftungsConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: LueftungsConfigEntry
) -> dict[str, Any]:
    """Diagnose des Config-Entries (keine Bereichsnamen, keine Secrets)."""
    hub = entry.runtime_data
    nodes = []
    # Knoten gleichzeitig lesen, je Knoten nacheinander
    readable = [n for n in hub.nodes.values() if n.available(hass) and n.supports(hass, ACTION_DIAGNOSE)]
    buffers = dict(
        zip(
            [n.mac for n in readable],
            await asyncio.gather(*(hub.reader.async_all(n) for n in readable)),
            strict=True,
        )
    )
    for node in sorted(hub.nodes.values(), key=lambda n: n.name):
        nodes.append(
            {
                "name": node.name,
                "mac_ende": node.mac.replace(":", "")[-6:],
                "esphome_name": node.esphome_name,
                "version": node.version_text(hass),
                "firmware_ok": node.firmware_ok(hass),
                "verbunden": node.available(hass),
                "busrolle": node.role(hass),
                "stockwerk": node.value(hass, "floor"),
                "adresse": node.address(hass),
                "eingaenge": node.value(hass, "inputs"),
                "raumlogik": node.value(hass, "room_logic"),
                "eigener_raumsensor": node.has_own_room_sensor(hass),
                "aktionen": {
                    action: node.supports(hass, action)
                    for action in ("aussenluft", "raumwerte", "anwesenheit", ACTION_DIAGNOSE, ACTION_CONFIG)
                },
                "optionen": node_options(entry, node.mac),
                "warnungen": hub.node_warnings(node),
                "gesendet": {
                    action: {
                        "werte": sent.data,
                        "zeit": sent.time.isoformat(),
                        "ok": sent.ok,
                        "fehler": sent.error,
                    }
                    for action, sent in hub.sent.get(node.mac, {}).items()
                },
                "entitaeten": dict(sorted(node.entities.items())),
                "einstellungen": node.settings,
                "diagnosepuffer": buffers.get(node.mac),
            }
        )
    return {
        "optionen": {
            "outdoor_temperature": hub.outdoor_temperature,
            "outdoor_humidity": hub.outdoor_humidity,
        },
        "letzte_sendung": hub.last_send.isoformat() if hub.last_send else None,
        "stockwerke": {
            floor["key"]: {
                "koordinator": floor["coordinator"],
                "warnungen": floor["warnings"],
                "knoten": [n["name"] for n in floor["nodes"]],
            }
            for floor in hub.overview()["floors"]
        },
        "knoten": nodes,
    }
