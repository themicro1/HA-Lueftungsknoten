"""Einstellungen im Knoten lesen und schreiben (``konfiguration``/``einstellen``, Firmware ab 2.12.0).

Name, Zone, Adresse, Gerätetyp, Sensoren, Abgleich und Raumlogik liegen im Flash des Knotens, nicht in HA.
Beschreibung: ``Lueftungsknoten/docs/home-assistant.md``, "Einrichtung über die Integration".
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import voluptuous as vol

from .const import ACTION_COMMAND, ACTION_CONFIG, ACTION_SET, SETTINGS_FIRMWARE
from .node import ESPHOME_DOMAIN, Node

CALL_TIMEOUT = 10.0

TYPE_OPEN, TYPE_SINGLE, TYPE_TWIN = 0, 1, 2
SENSOR_MODES = ["auto", "on", "off"]  # Reihenfolge der Auswahl in der Firmware
PRIORITY_MODES = ["off", "auto_only", "always"]
SENSORS = ("sht45", "scd41", "sgp41", "sps30")
DEFAULT_ZONES = {0: "Unten", 1: "Oben"}  # so nennt die Firmware Zonen ohne Namen


@dataclass(frozen=True)
class Setting:
    """Eine Einstellung: Schlüssel im Knoten und Art des Eingabefelds."""

    key: str
    unit: str | None = None
    options: tuple[str, ...] | None = None
    boolean: bool = False


# Formular -> Feldname (Übersetzung) -> Einstellung
CALIBRATION: dict[str, Setting] = {
    "ntc_1": Setting("ntc1_abgleich", "K"),
    "ntc_2": Setting("ntc2_abgleich", "K"),
    "ntc_3": Setting("ntc3_abgleich", "K"),
    "ntc_4": Setting("ntc4_abgleich", "K"),
    "swap_1": Setting("tausch_1", boolean=True),
    "swap_2": Setting("tausch_2", boolean=True),
    "defrost": Setting("abtauen", boolean=True),
    "defrost_by_flow": Setting("abtauen_luftstrom", boolean=True),
}
HUMIDITY: dict[str, Setting] = {
    "humidity_boost": Setting("feuchte_boost", options=tuple(PRIORITY_MODES)),
    "boost_on": Setting("boost_ab_feuchte", "%"),
    "boost_off": Setting("boost_bis_feuchte", "%"),
    "boost_overrun": Setting("boost_nachlauf", "min"),
    "boost_dew_point_gap": Setting("boost_taupunktabstand", "K"),
    "boost_strength_present": Setting("boost_staerke_anwesend", "%"),
    "boost_strength_absent": Setting("boost_staerke_abwesend", "%"),
    "long_phases_from": Setting("lange_phasen_ab_feuchte", "%"),
    "dry_strength": Setting("entfeuchten_staerke", "%"),
    "turbo_strength": Setting("turbo_staerke", "%"),
}
WINDOW: dict[str, Setting] = {
    "fog_protection": Setting("beschlagschutz", options=tuple(PRIORITY_MODES)),
    "edge_factor": Setting("fenster_randfaktor"),
    "fog_reserve": Setting("beschlag_unter_reserve", "K"),
    "wet_reserve": Setting("nass_unter_reserve", "K"),
    "drying_from": Setting("trocknen_ab_feuchte", "%"),
    "fog_strength": Setting("staerke_beschlag", "%"),
    "wet_strength": Setting("staerke_nass", "%"),
    "drying_max": Setting("trocknen_hoechstens", "h"),
}
FORMS = {"calibration": CALIBRATION, "humidity": HUMIDITY, "window": WINDOW}


class ConfigError(HomeAssistantError):
    """Einstellungen nicht lesbar oder vom Knoten abgelehnt."""


def zone_label(values: dict[str, Any]) -> str:
    """Name der Zone, wie ihn der Knoten anzeigt."""
    zone = int(values.get("zone", 0))
    return values.get("zone_name") or DEFAULT_ZONES.get(zone, f"Stockwerk {zone}")


def supports_setup(hass: HomeAssistant, node: Node) -> bool:
    """Knoten ist verbunden und lässt sich über die Integration einrichten."""
    return node.supports(hass, ACTION_CONFIG) and node.supports(hass, ACTION_SET)


async def _async_call(
    hass: HomeAssistant, node: Node, action: str, data: dict[str, Any], answer: bool
) -> Any:
    service = node.service_name(action)
    if service is None or not node.supports(hass, action):
        raise ConfigError(f"{node.name}: nicht verbunden oder Firmware unter {SETTINGS_FIRMWARE}")
    try:
        async with asyncio.timeout(CALL_TIMEOUT):
            return await hass.services.async_call(
                ESPHOME_DOMAIN, service, data, blocking=True, return_response=answer
            )
    except (HomeAssistantError, vol.Invalid, TimeoutError) as err:
        raise ConfigError(f"{node.name}: {action} fehlgeschlagen ({err!r})") from err


async def async_read_config(hass: HomeAssistant, node: Node) -> dict[str, Any]:
    """Alle Einstellungen: ``werte``, ``grenzen``, ``sensoren``, ``vorschlag_typ``, ``neustart_noetig``."""
    response = await _async_call(hass, node, ACTION_CONFIG, {}, True)
    if not isinstance(response, dict) or not isinstance(response.get("werte"), dict):
        raise ConfigError(f"{node.name}: unerwartete Antwort auf {ACTION_CONFIG}")
    # Der Knoten rechnet mit 32-Bit-Zahlen (0.1 -> 0.10000000149)
    values = {k: round(v, 3) if isinstance(v, float) else v for k, v in response["werte"].items()}
    limits = {k: [round(float(x), 3) for x in v] for k, v in response.get("grenzen", {}).items()}
    return {**response, "werte": values, "grenzen": limits}


async def async_write_config(hass: HomeAssistant, node: Node, values: dict[str, Any]) -> bool:
    """Werte im Knoten speichern, alle oder keinen. Rückgabe: Neustart nötig."""
    response = await _async_call(
        hass, node, ACTION_SET, {"werte": json.dumps(values, ensure_ascii=False)}, True
    )
    if not isinstance(response, dict) or not response.get("ok"):
        errors = response.get("fehler") if isinstance(response, dict) else response
        raise ConfigError(f"{node.name}: Einstellungen abgelehnt ({errors})")
    return bool(response.get("neustart_noetig"))


async def async_command(hass: HomeAssistant, node: Node, command: str) -> None:
    """Befehl ``erkennen`` oder ``neustart``."""
    await _async_call(hass, node, ACTION_COMMAND, {"befehl": command}, False)
