"""Zentrale der Integration: Knoten verfolgen, fehlende Werte senden, Zustand für die Anzeige bündeln."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import Any

from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    SOURCE_INTEGRATION_DISCOVERY,
    ConfigEntry,
    ConfigEntryChange,
)
from homeassistant.const import (
    CONF_MAC,
    EVENT_HOMEASSISTANT_STARTED,
    EVENT_SERVICE_REGISTERED,
)
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    discovery_flow,
    entity_registry as er,
    floor_registry as fr,
)
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import (
    ACTION_CONFIG,
    ACTION_DIAGNOSE,
    ACTION_OUTDOOR,
    ACTION_PRESENCE,
    ACTION_ROOM,
    CHANGE_COOLDOWN,
    CONF_NODES,
    CONF_OUTDOOR_HUMIDITY,
    CONF_OUTDOOR_TEMPERATURE,
    CONF_PRESENCE,
    CONF_ROOM_HUMIDITY,
    CONF_ROOM_TEMPERATURE,
    COORDINATOR_ROLES,
    DOMAIN,
    HUMIDITY_DELTA,
    INFO_WARNINGS,
    PRESENCE_ACTIVE_STATES,
    PRESENCE_COOLDOWN,
    REDISCOVER_COOLDOWN,
    SEND_INTERVAL,
    SIGNAL_UPDATED,
    TEMPERATURE_DELTA,
    THREAD_LINK_QUALITY_WEAK,
    THREAD_RSSI_WEAK,
    UNKNOWN_VALUE,
    WARN_ADDRESS_CONFLICT,
    WARN_FAN_FAULT,
    WARN_FIRMWARE,
    WARN_INPUTS_STALE,
    WARN_MULTIPLE_COORDINATORS,
    WARN_NO_COORDINATOR,
    WARN_OFFLINE,
    WARN_THREAD_WEAK,
    WARN_UNCONFIGURED,
)
from .entries import is_node_entry, known_macs, node_entries, node_options
from .node import ESPHOME_DOMAIN, Node, discover_nodes, floor_overview, has_value
from .node_config import ConfigError, async_read_config, supports_setup
from .reader import DiagnoseReader
from .room_properties import RoomPropertiesLink

_LOGGER = logging.getLogger(__name__)

SERVICE_TIMEOUT = 10.0  # s je Aufruf; ein hängender Knoten hält die anderen nicht auf

# Knoten-Entitäten, deren Änderung die Anzeige (Zone/Haus) betrifft
_WATCHED_NODE_KEYS = (
    "role",
    "zone",
    "configuration",
    "inputs",
    "air_balance",
    "participants",
    "floor_strength",
    "address_conflict",
    "fan_fault",
    "thread_link_quality",
    "thread_signal",
)


@dataclass
class SentValue:
    """Zuletzt an einen Knoten gesendeter Wert."""

    data: dict[str, Any]
    time: datetime
    ok: bool
    error: str | None = None


def _float_or_unknown(hass: HomeAssistant, entity_id: str | None) -> float:
    if not entity_id:
        return UNKNOWN_VALUE
    state = hass.states.get(entity_id)
    if not has_value(state):
        return UNKNOWN_VALUE
    try:
        return round(float(state.state), 2)  # type: ignore[union-attr]
    except ValueError:
        return UNKNOWN_VALUE


def _passed_through(hass: HomeAssistant, value: Any, own_entity: str | None) -> bool:
    """Wert ist der Messwert des Knotens selbst, nur weitergereicht (z. B. von einem Thermostat).

    Nur bei mehr als zwei Nachkommastellen: Gerundete Werte zweier Sensoren können zufällig gleich sein.
    """
    state = hass.states.get(own_entity) if own_entity else None
    if state is None or value is None:
        return False
    try:
        own, other = float(state.state), float(value)
    except (TypeError, ValueError):
        return False
    return own == other and round(own, 2) != own


def _attribute_or_unknown(hass: HomeAssistant, entity_id: str | None, attribute: str) -> float:
    state = hass.states.get(entity_id) if entity_id else None
    if state is None:
        return UNKNOWN_VALUE
    try:
        return round(float(state.attributes[attribute]), 2)
    except (KeyError, TypeError, ValueError):
        return UNKNOWN_VALUE


def presence_from_states(hass: HomeAssistant, entity_ids: list[str]) -> bool | None:
    """Eine Quelle "an" = jemand da; alle unbekannt = None (nicht senden, Knoten nimmt "jemand da" an)."""
    known = False
    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        if not has_value(state):
            continue
        known = True
        value = state.state  # type: ignore[union-attr]
        if value in PRESENCE_ACTIVE_STATES:
            return True
        # Zone: Zustand = Anzahl Personen darin
        if entity_id.startswith("zone."):
            try:
                if int(float(value)) > 0:
                    return True
            except ValueError:
                pass
    return False if known else None


def _significant(prev: SentValue | None, data: dict[str, Any]) -> bool:
    if prev is None or not prev.ok:
        return True
    for key, value in data.items():
        old = prev.data.get(key)
        if isinstance(value, bool) or old is None:
            if value != old:
                return True
            continue
        if (value == UNKNOWN_VALUE) != (old == UNKNOWN_VALUE):
            return True
        delta = HUMIDITY_DELTA if key == "feuchte" else TEMPERATURE_DELTA
        if abs(float(value) - float(old)) >= delta:
            return True
    return False


class LueftungsHub:
    """Verfolgt die Knoten und sendet ihnen die fehlenden Werte."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Hub für einen Config-Entry."""
        self.hass = hass
        self.entry = entry
        self.house_device_id: str | None = None  # Gerät "Haus", gesetzt beim Einrichten
        self.nodes: dict[str, Node] = {}
        self.sent: dict[str, dict[str, SentValue]] = {}
        self.last_send: datetime | None = None
        self._listeners: list[CALLBACK_TYPE] = []
        self._known_zones: list[set[str]] = []  # je Plattform: Zonen mit angelegten Entitäten
        self._unsubs: list[CALLBACK_TYPE] = []
        self._state_unsub: CALLBACK_TYPE | None = None
        self._started_unsub: CALLBACK_TYPE | None = None
        self._source_map: dict[str, set[str]] = {}
        self._presence_map: dict[str, set[str]] = {}
        self._role_map: dict[str, str] = {}
        self._lock = asyncio.Lock()
        self.reader = DiagnoseReader(hass)
        self._settings: dict[str, dict[str, Any]] = {}  # je MAC, zuletzt gelesen
        self._stale_settings: set[str] = set()
        self.room_properties = RoomPropertiesLink(hass, lambda: self.nodes, self._on_rooms_changed)
        self._force_nodes: set[str] = set()
        self._presence_nodes: set[str] = set()
        self._change_debouncer = Debouncer(
            hass,
            _LOGGER,
            cooldown=CHANGE_COOLDOWN,
            immediate=True,
            function=self._async_send_changes,
            background=True,
        )
        self._presence_debouncer = Debouncer(
            hass,
            _LOGGER,
            cooldown=PRESENCE_COOLDOWN,
            immediate=True,
            function=self._async_send_presence_changes,
            background=True,
        )
        self._rediscover_debouncer = Debouncer(
            hass,
            _LOGGER,
            cooldown=REDISCOVER_COOLDOWN,
            immediate=False,
            function=self._async_rediscover,
            background=True,
        )

    # ------------------------------------------------------------------ Lebenszyklus

    @property
    def outdoor_temperature(self) -> str | None:
        """Quelle Außentemperatur."""
        return self.entry.options.get(CONF_OUTDOOR_TEMPERATURE)

    @property
    def outdoor_humidity(self) -> str | None:
        """Quelle Außenfeuchte."""
        return self.entry.options.get(CONF_OUTDOOR_HUMIDITY)

    async def async_setup(self) -> None:
        """Knoten finden, Ereignisse abonnieren, Senden einplanen."""
        self.nodes = self._added_nodes()
        self._unsubs.append(
            async_dispatcher_connect(self.hass, SIGNAL_CONFIG_ENTRY_CHANGED, self._on_entry_changed)
        )
        self.hass.async_create_background_task(
            self._async_initial_settings(), "lueftungsknoten_settings", eager_start=False
        )
        await self.room_properties.async_start()
        self._subscribe_states()
        self._unsubs.append(async_track_time_interval(self.hass, self._async_periodic, SEND_INTERVAL))
        self._unsubs.append(
            self.hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, self._on_registry_event)
        )
        self._unsubs.append(
            self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, self._on_registry_event)
        )
        for registry_event in (ar.EVENT_AREA_REGISTRY_UPDATED, fr.EVENT_FLOOR_REGISTRY_UPDATED):
            self._unsubs.append(self.hass.bus.async_listen(registry_event, self._on_registry_event))
        self._unsubs.append(self.hass.bus.async_listen(EVENT_SERVICE_REGISTERED, self._on_service_registered))
        if self.hass.is_running:
            self.hass.async_create_background_task(self.async_send(force=True), "lueftungsknoten_send")
        else:
            self._started_unsub = self.hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STARTED, self._async_on_started
            )

    async def async_unload(self) -> None:
        """Alles abbestellen."""
        self.room_properties.async_stop()
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._started_unsub:
            self._started_unsub()
            self._started_unsub = None
        if self._state_unsub:
            self._state_unsub()
            self._state_unsub = None
        self._change_debouncer.async_shutdown()
        self._presence_debouncer.async_shutdown()
        self._rediscover_debouncer.async_shutdown()

    @callback
    def async_add_listener(self, update: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Entität/Karte über Änderungen informieren."""
        self._listeners.append(update)

        @callback
        def remove() -> None:
            self._listeners.remove(update)

        return remove

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    # ------------------------------------------------------------------ Ereignisse

    async def _async_on_started(self, _event: Event) -> None:
        self._started_unsub = None  # ``async_listen_once`` hat sich selbst abbestellt
        await self.async_send(force=True)

    async def _async_periodic(self, _now: datetime) -> None:
        self._offer_new_nodes()
        await self.async_send(force=True)

    @callback
    def _on_registry_event(self, event: Event) -> None:
        self._rediscover_debouncer.async_schedule_call()

    @callback
    def _on_service_registered(self, event: Event) -> None:
        if event.data.get("domain") != ESPHOME_DOMAIN:
            return
        service = str(event.data.get("service", ""))
        if service.endswith(f"_{ACTION_CONFIG}"):
            self._rediscover_debouncer.async_schedule_call()  # vielleicht ein neuer Knoten
        for node in self.nodes.values():
            if service in {
                node.service_name(self.hass, a)
                for a in (ACTION_OUTDOOR, ACTION_ROOM, ACTION_PRESENCE, ACTION_DIAGNOSE, ACTION_CONFIG)
            }:
                # Knoten gerade (neu) verbunden, z. B. nach OTA auf 2.10.0
                self._force_nodes.add(node.mac)
                self._stale_settings.add(node.mac)  # neu lesen
                self._rediscover_debouncer.async_schedule_call()

    @callback
    def _on_entry_changed(self, change: ConfigEntryChange, entry: ConfigEntry) -> None:
        """Knoten hinzugefügt, eingestellt oder entfernt."""
        if entry.domain != DOMAIN or not is_node_entry(entry):
            return
        mac = entry.data[CONF_MAC]
        added = change is not ConfigEntryChange.REMOVED and mac in node_entries(self.hass)
        if added != (mac in self.nodes):
            self._rediscover_debouncer.async_schedule_call()
        elif added:
            self._on_rooms_changed()  # Quellen geändert

    def _added_nodes(self) -> dict[str, Node]:
        """Knoten mit eigenem Eintrag; andere werden nur angeboten, nicht angeschrieben."""
        found = discover_nodes(self.hass)
        if CONF_NODES in self.entry.options:
            return found  # bis 0.7 galten alle Knoten als hinzugefügt; Übernahme läuft
        added = node_entries(self.hass)
        return {mac: node for mac, node in found.items() if mac in added}

    @callback
    def _offer_new_nodes(self) -> None:
        """Verbundene Knoten ohne Eintrag unter "Entdeckt" anbieten."""
        if CONF_NODES in self.entry.options:
            return  # erst die bisherigen Knoten übernehmen
        known = known_macs(self.hass)
        for mac, node in discover_nodes(self.hass).items():
            if mac in known or not node.available(self.hass):
                continue
            if node.has_settings(self.hass) and not supports_setup(self.hass, node):
                continue  # Aktionen noch nicht angemeldet
            discovery_flow.async_create_flow(
                self.hass, DOMAIN, {"source": SOURCE_INTEGRATION_DISCOVERY}, {CONF_MAC: mac}
            )

    @callback
    def _on_rooms_changed(self) -> None:
        """Raumeigenschaften oder Auswahl am Knoten geändert: andere Quellen beobachten, ggf. senden."""
        self._subscribe_states()
        self._change_debouncer.async_schedule_call()
        self._notify()

    async def _async_rediscover(self) -> None:
        before = set(self.nodes)
        self.nodes = self._added_nodes()
        self._force_nodes |= self.nodes.keys() - before
        await self.async_refresh_settings()
        self._offer_new_nodes()
        self.room_properties.nodes_changed()
        self._subscribe_states()
        self._notify()
        if self._force_nodes:
            forced = set(self._force_nodes)
            self._force_nodes.clear()
            await self.async_send(only=forced, force=True)

    async def _async_initial_settings(self) -> None:
        await self.async_refresh_settings()
        self._offer_new_nodes()
        self._notify()

    async def async_refresh_settings(self) -> None:
        """Einstellungen der Knoten ab Firmware 2.12.0 lesen, soweit noch nicht bekannt."""
        for mac, node in self.nodes.items():
            node.settings = self._settings.get(mac)
        missing = [
            node
            for mac, node in self.nodes.items()
            if (node.settings is None or mac in self._stale_settings)
            and node.supports(self.hass, ACTION_CONFIG)
        ]
        results = await asyncio.gather(
            *(async_read_config(self.hass, node) for node in missing), return_exceptions=True
        )
        for node, result in zip(missing, results, strict=True):
            if isinstance(result, ConfigError):
                _LOGGER.debug("Einstellungen nicht gelesen: %s", result)
            elif isinstance(result, BaseException):
                raise result
            else:
                self.async_settings_read(node, result["werte"])

    @callback
    def async_settings_read(self, node: Node, settings: dict[str, Any]) -> None:
        """Einstellungen merken; ein Gerät ohne eigenen Namen in HA heißt wie im Knoten gespeichert."""
        self._settings[node.mac] = settings
        self._stale_settings.discard(node.mac)
        node.settings = settings
        dev_reg = dr.async_get(self.hass)
        device = dev_reg.async_get(node.device_id)
        if (name := settings.get("name")) and device is not None and device.name_by_user is None:
            dev_reg.async_update_device(device.id, name_by_user=name)
            node.name = name

    @callback
    def _subscribe_states(self) -> None:
        if self._state_unsub:
            self._state_unsub()
        self._source_map = {}
        self._presence_map = {}
        self._role_map = {}
        watched: set[str] = set()
        for source in (self.outdoor_temperature, self.outdoor_humidity):
            if source:
                watched.add(source)
        for mac, node in self.nodes.items():
            opts = node_options(self.hass, mac)
            for source in self.room_sources(node).values():
                if source:
                    self._source_map.setdefault(source, set()).add(mac)
                    watched.add(source)
            for source in opts.get(CONF_PRESENCE, []):
                self._presence_map.setdefault(source, set()).add(mac)
                watched.add(source)
            for key in _WATCHED_NODE_KEYS:
                if entity_id := node.entity_id(key):
                    watched.add(entity_id)
            if role_entity := node.entity_id("role"):
                self._role_map[role_entity] = mac
        # Fensterkontakte nur für die Anzeige
        watched |= self.room_properties.watched_entities()
        self._state_unsub = (
            async_track_state_change_event(self.hass, sorted(watched), self._on_state_change)
            if watched
            else None
        )

    @callback
    def _on_state_change(self, event: Event) -> None:
        entity_id: str = event.data["entity_id"]
        if entity_id in (self.outdoor_temperature, self.outdoor_humidity) or entity_id in self._source_map:
            self._change_debouncer.async_schedule_call()
        if entity_id in self._presence_map:
            self._presence_nodes |= self._presence_map[entity_id]
            self._presence_debouncer.async_schedule_call()
        if (mac := self._role_map.get(entity_id)) is not None:
            old = event.data.get("old_state")
            new = event.data.get("new_state")
            if (old.state if old else None) != (new.state if new else None):
                # Rolle gewechselt oder Knoten wieder da: sofort alles an diesen Knoten
                self._force_nodes.add(mac)
                self._change_debouncer.async_schedule_call()
        self._notify()

    # ------------------------------------------------------------------ Senden

    async def _async_send_changes(self) -> None:
        forced = set(self._force_nodes)
        self._force_nodes.clear()
        await self.async_send(force=False, force_nodes=forced)

    async def _async_send_presence_changes(self) -> None:
        macs = set(self._presence_nodes)
        self._presence_nodes.clear()
        await self.async_send(only=macs, force=False, actions={ACTION_PRESENCE})

    async def async_send(
        self,
        *,
        force: bool,
        only: set[str] | None = None,
        actions: set[str] | None = None,
        force_nodes: set[str] | None = None,
    ) -> None:
        """Werte an die Knoten senden.

        ``force``: auch unveränderte Werte (5-min-Raster). ``only``: nur diese Knoten (MAC).
        ``force_nodes``: an diese Knoten auch unveränderte Werte (Rollenwechsel, wieder verbunden).
        Die Busrolle wird bei jedem Aufruf neu gelesen.
        """
        actions = actions or {ACTION_OUTDOOR, ACTION_ROOM, ACTION_PRESENCE}
        async with self._lock:
            outdoor = {
                "temperatur": _float_or_unknown(self.hass, self.outdoor_temperature),
                "feuchte": _float_or_unknown(self.hass, self.outdoor_humidity),
            }
            sent_any = False
            for mac, node in list(self.nodes.items()):
                if only is not None and mac not in only:
                    continue
                if not node.available(self.hass):
                    continue
                opts = node_options(self.hass, mac)
                node_force = force or (force_nodes is not None and mac in force_nodes)
                if (
                    ACTION_OUTDOOR in actions
                    and (self.outdoor_temperature or self.outdoor_humidity)
                    and node.role(self.hass) in COORDINATOR_ROLES
                ):
                    sent_any |= await self._send(node, ACTION_OUTDOOR, outdoor, node_force)
                if (
                    ACTION_ROOM in actions
                    # auch mit eigenem Raumsensor: Die Firmware entscheidet, welchen Wert sie nimmt
                    and (room := self.room_values(node)) is not None
                ):
                    sent_any |= await self._send(node, ACTION_ROOM, room, node_force)
                if ACTION_PRESENCE in actions and opts.get(CONF_PRESENCE):
                    present = presence_from_states(self.hass, opts[CONF_PRESENCE])
                    if present is not None:
                        sent_any |= await self._send(node, ACTION_PRESENCE, {"anwesend": present}, node_force)
            if sent_any:
                self.last_send = dt_util.utcnow()
                self._notify()

    async def _send(self, node: Node, action: str, data: dict[str, Any], force: bool) -> bool:
        """Eine Aktion an einen Knoten; True, wenn gesendet wurde."""
        if not node.supports(self.hass, action):
            return False
        prev = self.sent.get(node.mac, {}).get(action)
        if not force and not _significant(prev, data):
            return False
        if (
            force
            and prev is not None
            and prev.ok
            and prev.data == data
            and (dt_util.utcnow() - prev.time).total_seconds() < CHANGE_COOLDOWN
        ):
            return False  # gerade eben genau so gesendet
        service = node.service_name(self.hass, action)
        assert service is not None
        try:
            async with asyncio.timeout(SERVICE_TIMEOUT):
                await self.hass.services.async_call(ESPHOME_DOMAIN, service, data, blocking=True)
        except (HomeAssistantError, vol.Invalid, TimeoutError) as err:
            if prev is None or prev.ok:
                _LOGGER.warning("Senden an %s (%s) fehlgeschlagen: %r", node.name, action, err)
            self.sent.setdefault(node.mac, {})[action] = SentValue(data, dt_util.utcnow(), False, repr(err))
            return False
        _LOGGER.debug("%s: %s %s", node.name, action, data)
        self.sent.setdefault(node.mac, {})[action] = SentValue(data, dt_util.utcnow(), True)
        return True

    # ------------------------------------------------------------------ Raumwerte

    def room_sources(self, node: Node) -> dict[str, str | None]:
        """Woher die Raumwerte kommen: eigene Auswahl, sonst Thermostat aus Raumeigenschaften.

        Entitäten des Knotens selbst zählen nicht: Er bekäme sonst seinen eigenen Messwert als Ersatz zurück.
        Rückgabe: {"temperature": entity_id, "humidity": entity_id, "climate": entity_id}; nur eines von
        Auswahl (temperature/humidity) oder climate ist gesetzt.
        """
        opts = node_options(self.hass, node.mac)
        temperature, humidity = opts.get(CONF_ROOM_TEMPERATURE), opts.get(CONF_ROOM_HUMIDITY)
        if (temperature or humidity) and not (
            node.owns(self.hass, temperature) or node.owns(self.hass, humidity)
        ):
            return {"temperature": temperature, "humidity": humidity}
        room = self.room_properties.room(node)
        if room is not None and room.climate_entity and not node.owns(self.hass, room.climate_entity):
            return {"climate": room.climate_entity}
        return {}

    def room_values(self, node: Node) -> dict[str, float] | None:
        """Raumwerte für die Aktion raumwerte, None ohne Quelle.

        Reicht die Quelle nur den Messwert des Knotens weiter, sind beide Werte unbekannt: Als Ersatz für
        den eigenen Sensor taugt sie nicht, beim Ausfall bliebe der letzte Wert stehen.
        """
        sources = self.room_sources(node)
        if climate := sources.get("climate"):
            state = self.hass.states.get(climate)
            attributes = state.attributes if state else {}
            raw = (attributes.get("current_temperature"), attributes.get("current_humidity"))
            values = {
                "temperatur": _attribute_or_unknown(self.hass, climate, "current_temperature"),
                "feuchte": _attribute_or_unknown(self.hass, climate, "current_humidity"),
            }
        elif sources.get("temperature") or sources.get("humidity"):
            raw = tuple(
                state.state if (state := self.hass.states.get(source or "")) else None
                for source in (sources.get("temperature"), sources.get("humidity"))
            )
            values = {
                "temperatur": _float_or_unknown(self.hass, sources.get("temperature")),
                "feuchte": _float_or_unknown(self.hass, sources.get("humidity")),
            }
        else:
            return None
        own = (node.entity_id("room_temperature"), node.entity_id("room_humidity"))
        if any(_passed_through(self.hass, *pair) for pair in zip(raw, own, strict=True)):
            return dict.fromkeys(values, UNKNOWN_VALUE)
        return values

    def room_overview(self, node: Node) -> dict[str, Any] | None:
        """Raum des Knotens aus Raumeigenschaften: Thermostat, Fenster (offen/gekippt), Behang."""
        room = self.room_properties.room(node)
        if room is None:
            return None
        windows = []
        for window in room.windows:
            states = [self.hass.states.get(e) for e in window["contacts"]]
            known = [s.state for s in states if has_value(s)]  # type: ignore[union-attr]
            opened = [v for v in known if v not in ("off", "closed")]
            windows.append(
                {
                    "name": window["name"],
                    "kind": window["kind"],
                    "open": bool(opened) if known else None,
                    "tilted": any(v == "tilted" for v in opened),
                    "contacts": window["contacts"],
                    "covers": window["covers"],
                }
            )
        return {
            "climate_entity": room.climate_entity,
            "room_values_from": "room_properties" if "climate" in self.room_sources(node) else None,
            "windows": windows,
            "windows_open": sum(1 for w in windows if w["open"]),
        }

    # ------------------------------------------------------------------ Anzeige

    def zones(self) -> dict[str, str]:
        """Zonen, auf denen gerade Knoten arbeiten: Schlüssel -> Name, Reihenfolge der Firmware."""
        found: dict[str, tuple[int, str]] = {}
        for node in self.nodes.values():
            key = node.zone_key(self.hass)
            label = node.zone_label(self.hass)
            if key is None or label is None:
                continue
            candidate = (node.zone_order(self.hass), label)
            found[key] = min(found.get(key, candidate), candidate)
        return {key: label for key, (_, label) in sorted(found.items(), key=lambda item: item[1])}

    @callback
    def async_track_zones(self, add: Callable[[dict[str, str]], None]) -> CALLBACK_TYPE:
        """``add`` mit den vorhandenen Zonen aufrufen, später mit jedem neu hinzugekommenen."""
        known: set[str] = set()

        @callback
        def check() -> None:
            new = {key: label for key, label in self.zones().items() if key not in known}
            if new:
                known.update(new)
                add(new)

        self._known_zones.append(known)
        remove_listener = self.async_add_listener(check)

        @callback
        def stop() -> None:
            remove_listener()
            self._known_zones[:] = [entry for entry in self._known_zones if entry is not known]

        check()
        return stop

    @callback
    def forget_zone(self, zone: str) -> None:
        """Gerät der Zone wurde gelöscht: bei Bedarf wieder neu anlegen."""
        for known in self._known_zones:
            known.discard(zone)

    def nodes_in_zone(self, zone: str) -> list[Node]:
        """Knoten einer Zone, nach Name sortiert."""
        return sorted(
            (n for n in self.nodes.values() if n.zone_key(self.hass) == zone),
            key=lambda n: n.name,
        )

    def coordinators(self, zone: str) -> list[Node]:
        """Knoten mit Busrolle Koordinator/Allein in der Zone."""
        return [
            n
            for n in self.nodes_in_zone(zone)
            if n.available(self.hass) and n.role(self.hass) in COORDINATOR_ROLES
        ]

    def coordinator(self, zone: str) -> Node | None:
        """Der Koordinator der Zone (bei mehreren der erste)."""
        coordinators = self.coordinators(zone)
        return coordinators[0] if coordinators else None

    def node_warnings(self, node: Node) -> list[str]:
        """Warnungen eines Knotens (Codes)."""
        hass = self.hass
        if not node.available(hass):
            return [WARN_OFFLINE]
        warnings: list[str] = []
        if not node.firmware_ok(hass):
            warnings.append(WARN_FIRMWARE)
        if node.unconfigured(hass):
            warnings.append(WARN_UNCONFIGURED)
        if node.is_on(hass, "fan_fault"):
            warnings.append(WARN_FAN_FAULT)
        if node.is_on(hass, "address_conflict"):
            warnings.append(WARN_ADDRESS_CONFLICT)
        inputs = node.value(hass, "inputs") or ""
        if "zu alt" in inputs:
            warnings.append(WARN_INPUTS_STALE)
        quality = node.number(hass, "thread_link_quality")
        signal = node.number(hass, "thread_signal")
        if (quality is not None and quality <= THREAD_LINK_QUALITY_WEAK) or (
            signal is not None and signal < THREAD_RSSI_WEAK
        ):
            warnings.append(WARN_THREAD_WEAK)
        return warnings

    def zone_warnings(self, zone: str) -> list[str]:
        """Warnungen des Busses einer Zone."""
        online = [
            n for n in self.nodes_in_zone(zone) if n.available(self.hass) and not n.unconfigured(self.hass)
        ]
        if not online:
            return []
        count = len(self.coordinators(zone))
        if count == 0:
            return [WARN_NO_COORDINATOR]
        if count > 1:
            return [WARN_MULTIPLE_COORDINATORS]
        return []

    def all_warnings(self) -> list[dict[str, str]]:
        """Alle Warnungen im Haus: [{"knoten"|"zone": …, "warnung": code}]."""
        result: list[dict[str, str]] = []
        for zone, label in self.zones().items():
            result.extend({"zone": label, "warnung": w} for w in self.zone_warnings(zone))
        for node in sorted(self.nodes.values(), key=lambda n: n.name):
            result.extend({"knoten": node.name, "warnung": w} for w in self.node_warnings(node))
        return result

    def has_problem(self) -> bool:
        """Mindestens eine Warnung, die kein reiner Hinweis ist."""
        return any(w["warnung"] not in INFO_WARNINGS for w in self.all_warnings())

    def node_overview(self, node: Node) -> dict[str, Any]:
        """Knoten für Karte und Websocket."""
        hass = self.hass
        return {
            "mac": node.mac,
            "name": node.name,
            "short_name": node.short_name(),
            "device_id": node.device_id,
            "area_id": node.area_id,
            "zone": node.zone_key(hass),
            "floor": floor_overview(hass, node.area_id),
            "version": node.version_text(hass),
            "firmware_ok": node.firmware_ok(hass),
            "available": node.available(hass),
            "live": node.supports(hass, ACTION_DIAGNOSE),
            "role": node.role(hass),
            "own_room_sensor": node.has_own_room_sensor(hass),
            "room": self.room_overview(node),
            "entities": dict(sorted(node.entities.items())),
            "warnings": self.node_warnings(node),
        }

    def overview(self) -> dict[str, Any]:
        """Hausübersicht für die Lovelace-Karte."""
        zones = []
        for key, label in self.zones().items():
            coordinator = self.coordinator(key)
            zones.append(
                {
                    "key": key,
                    "name": label,
                    "coordinator": coordinator.mac if coordinator else None,
                    "warnings": self.zone_warnings(key),
                    "nodes": [self.node_overview(n) for n in self.nodes_in_zone(key)],
                }
            )
        unassigned = [
            self.node_overview(n)
            for n in sorted(self.nodes.values(), key=lambda n: n.name)
            if n.zone_key(self.hass) is None
        ]
        return {
            "zones": zones,
            "unassigned": unassigned,
            "outdoor": {"temperature": self.outdoor_temperature, "humidity": self.outdoor_humidity},
            "last_send": self.last_send.isoformat() if self.last_send else None,
            "room_properties": self.room_properties.loaded,
            "room_properties_api": self.room_properties.status,
        }
