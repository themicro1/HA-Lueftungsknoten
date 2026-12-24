"""Konstanten der Integration Lüftungsknoten."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "lueftungsknoten"
VERSION: Final = "0.10.1"

# Optionen
CONF_OUTDOOR_TEMPERATURE: Final = "outdoor_temperature"
CONF_OUTDOOR_HUMIDITY: Final = "outdoor_humidity"
CONF_NODES: Final = "nodes"
CONF_ROOM_TEMPERATURE: Final = "room_temperature"
CONF_ROOM_HUMIDITY: Final = "room_humidity"
CONF_PRESENCE: Final = "presence"

# Senden
SEND_INTERVAL: Final = timedelta(minutes=5)
CHANGE_COOLDOWN: Final = 30.0  # s: Änderungen höchstens alle 30 s senden
PRESENCE_COOLDOWN: Final = 2.0  # s
REDISCOVER_COOLDOWN: Final = 5.0  # s
UNKNOWN_VALUE: Final = -999.0  # außerhalb des gültigen Bereichs = unbekannt
TEMPERATURE_DELTA: Final = 0.2  # K: kleinere Änderungen warten auf das 5-min-Raster
HUMIDITY_DELTA: Final = 1.0  # % rF
VALUE_LIFETIME: Final = timedelta(minutes=30)  # so lange gilt ein Wert im Knoten

ACTION_OUTDOOR: Final = "aussenluft"
ACTION_ROOM: Final = "raumwerte"
# Einrichtung (ab Firmware 2.12.0), siehe node_config.py
ACTION_CONFIG: Final = "konfiguration"
ACTION_SET: Final = "einstellen"
ACTION_COMMAND: Final = "kommando"
SETTINGS_FIRMWARE: Final = "2.12.0"
ACTION_PRESENCE: Final = "anwesenheit"
ACTION_DIAGNOSE: Final = "diagnose"  # ab Firmware 2.11.0, nur lesen

# Firmware
MIN_FIRMWARE: Final = (2, 10, 0)
NODE_MODEL: Final = "luefterknoten"
NODE_MANUFACTURER: Final = "eigenbau"

# Busrolle (Texte der Firmware)
ROLE_COORDINATOR: Final = "Koordinator"
ROLE_ALONE: Final = "Allein (Notbetrieb)"
ROLE_PARTICIPANT: Final = "Teilnehmer"
ROLE_SEARCH: Final = "Suche"
ROLE_UNCONFIGURED: Final = "Nicht konfiguriert"
COORDINATOR_ROLES: Final = frozenset({ROLE_COORDINATOR, ROLE_ALONE})

# Gerät "Haus" in den unique_ids; Zonen stehen dort mit ihrem Schlüssel
HOUSE_SCOPE: Final = "house"

# Anwesenheit: diese Zustände bedeuten "jemand da"
PRESENCE_ACTIVE_STATES: Final = frozenset({"on", "home", "open", "playing"})

# Thread: darunter gilt die Funkstrecke als schwach
THREAD_LINK_QUALITY_WEAK: Final = 1
THREAD_RSSI_WEAK: Final = -85

# Warnungen (Codes; Texte in den Übersetzungen und in der Karte)
WARN_OFFLINE: Final = "offline"
WARN_FIRMWARE: Final = "firmware_old"
WARN_FAN_FAULT: Final = "fan_fault"
WARN_ADDRESS_CONFLICT: Final = "address_conflict"
WARN_INPUTS_STALE: Final = "inputs_stale"
WARN_THREAD_WEAK: Final = "thread_weak"
WARN_UNCONFIGURED: Final = "unconfigured"
WARN_NO_COORDINATOR: Final = "no_coordinator"
WARN_MULTIPLE_COORDINATORS: Final = "multiple_coordinators"

# Warnungen, die nur informieren (kein Problem-Zustand)
INFO_WARNINGS: Final = frozenset({WARN_FIRMWARE})

# Dispatcher: Zustand im Hub hat sich geändert (für Entitäten an den Einträgen der Knoten)
SIGNAL_UPDATED: Final = f"{DOMAIN}_updated"

CARD_URL: Final = "/lueftungsknoten/lueftungsknoten-card.js"
