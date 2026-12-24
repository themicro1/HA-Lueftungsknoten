"""Diagnose-Download: Knoten, Rollen, Eingänge, gesendete Werte, Diagnosepuffer der Knoten."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from homeassistant.const import CONF_MAC
from homeassistant.core import HomeAssistant

from .const import ACTION_CONFIG, ACTION_DIAGNOSE
from .entries import is_node_entry, loaded_hub, node_options
from .firmware import DATA_FIRMWARE

if TYPE_CHECKING:
    from . import LueftungsConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: LueftungsConfigEntry
) -> dict[str, Any]:
    """Diagnose des ganzen Hauses oder eines Knotens (keine Bereichsnamen, keine Secrets)."""
    if not is_node_entry(entry):
        hub, selected = entry.runtime_data, None
    elif (hub := loaded_hub(hass)) is None:
        return {"optionen": dict(entry.options), "haus": "nicht geladen"}
    else:
        selected = entry.data[CONF_MAC]
    chosen = [n for n in hub.nodes.values() if selected in (None, n.mac)]
    nodes = []
    # Knoten gleichzeitig lesen, je Knoten nacheinander
    readable = [n for n in chosen if n.available(hass) and n.supports(hass, ACTION_DIAGNOSE)]
    buffers = dict(
        zip(
            [n.mac for n in readable],
            await asyncio.gather(*(hub.reader.async_all(n) for n in readable)),
            strict=True,
        )
    )
    for node in sorted(chosen, key=lambda n: n.name):
        nodes.append(
            {
                "name": node.name,
                "mac_ende": node.mac.replace(":", "")[-6:],
                "esphome_name": node.esphome_name,
                "version": node.version_text(hass),
                "firmware_ok": node.firmware_ok(hass),
                "verbunden": node.available(hass),
                "busrolle": node.role(hass),
                "zone": node.zone_label(hass),
                "adresse": node.address(hass),
                "eingaenge": node.value(hass, "inputs"),
                "raumlogik": node.value(hass, "room_logic"),
                "eigener_raumsensor": node.has_own_room_sensor(hass),
                "aktionen": {
                    action: node.supports(hass, action)
                    for action in ("aussenluft", "raumwerte", "anwesenheit", ACTION_DIAGNOSE, ACTION_CONFIG)
                },
                "optionen": node_options(hass, node.mac),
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
    firmware = hass.data[DATA_FIRMWARE].firmware
    return {
        "optionen": {
            "outdoor_temperature": hub.outdoor_temperature,
            "outdoor_humidity": hub.outdoor_humidity,
        },
        "firmware": {"datei": firmware.configuration, "version": firmware.version} if firmware else None,
        "letzte_sendung": hub.last_send.isoformat() if hub.last_send else None,
        "zonen": {
            zone["key"]: {
                "koordinator": zone["coordinator"],
                "warnungen": zone["warnings"],
                "knoten": [n["name"] for n in zone["nodes"]],
            }
            for zone in hub.overview()["zones"]
        },
        "knoten": nodes,
    }
