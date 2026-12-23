"""Einträge der Integration: einer für das Haus (Außenluft, Zonen) und einer je Knoten."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.const import CONF_MAC
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_call_later

from .const import CONF_NODES, DOMAIN
from .node import ESPHOME_DOMAIN, discover_nodes

if TYPE_CHECKING:
    from .hub import LueftungsHub

# Neuere HA-Versionen führen ein Gerät je Eintrag: Der Knoten hat dort eines bei ESPHome (mit den
# Entitäten) und eines hier. Ältere führen beide Einträge am selben Gerät.
_DEVICE_PER_ENTRY = hasattr(dr.DeviceEntry, "config_entry_id")
_MIRRORED = ("area_id", "name_by_user")
_ADOPT_DELAY = 1.0  # s; ESPHome legt seine Entitäten in einem Rutsch an


def is_node_entry(entry: ConfigEntry) -> bool:
    """Eintrag eines Knotens (sonst: Haus)."""
    return CONF_MAC in entry.data


def house_entry(hass: HomeAssistant) -> ConfigEntry | None:
    """Eintrag des Hauses."""
    return hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, DOMAIN)


def loaded_hub(hass: HomeAssistant) -> LueftungsHub | None:
    """Hub des Hauses, wenn der Eintrag geladen ist."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return next((entry.runtime_data for entry in entries if not is_node_entry(entry)), None)


def node_entries(hass: HomeAssistant) -> dict[str, ConfigEntry]:
    """Hinzugefügte Knoten (MAC -> Eintrag), ohne deaktivierte."""
    entries = hass.config_entries.async_entries(DOMAIN, include_ignore=False, include_disabled=False)
    return {entry.data[CONF_MAC]: entry for entry in entries if is_node_entry(entry)}


def known_macs(hass: HomeAssistant) -> set[str]:
    """Knoten, die nicht mehr angeboten werden: hinzugefügt, deaktiviert oder ignoriert."""
    return {entry.unique_id for entry in hass.config_entries.async_entries(DOMAIN) if entry.unique_id}


def node_options(hass: HomeAssistant, mac: str) -> dict[str, Any]:
    """Optionen eines Knotens (Raumwerte-Quellen, Anwesenheit)."""
    if (entry := node_entries(hass).get(mac)) is not None:
        return dict(entry.options)
    house = house_entry(hass)  # Übernahme aus 0.7 läuft noch
    return dict(house.options.get(CONF_NODES, {}).get(mac, {})) if house else {}


async def async_import_nodes(hass: HomeAssistant, house: ConfigEntry) -> None:
    """Bis 0.7 standen alle Knoten im Eintrag des Hauses: je Knoten einen eigenen anlegen.

    Ein abgebrochener Lauf ist unschädlich: Die alten Optionen verschwinden erst am Ende,
    vorhandene Einträge bleiben.
    """
    nodes = discover_nodes(hass)
    stored: dict[str, dict[str, Any]] = house.options[CONF_NODES]
    macs = [mac for mac, node in nodes.items() if mac in stored or not node.unconfigured(hass)]
    macs += [mac for mac in stored if mac not in nodes]
    for mac in macs:
        await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_IMPORT},
            data={
                CONF_MAC: mac,
                "name": nodes[mac].name if mac in nodes else mac.replace(":", "")[-6:],
                "options": dict(stored.get(mac, {})),
            },
        )
    hass.config_entries.async_update_entry(
        house, options={key: value for key, value in house.options.items() if key != CONF_NODES}
    )


@callback
def async_setup_node_device(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Gerät des Knotens unter "Lüftungsknoten" führen; Bereich und Name gelten für beide Geräte."""
    mac: str = entry.data[CONF_MAC]
    if (node := discover_nodes(hass).get(mac)) is None:
        raise ConfigEntryNotReady(f"{entry.title}: Gerät fehlt in der ESPHome-Integration")
    dev_reg = dr.async_get(hass)
    connection = (dr.CONNECTION_NETWORK_MAC, mac)
    if not _DEVICE_PER_ENTRY:
        dev_reg.async_get_or_create(config_entry_id=entry.entry_id, connections={connection})
        return

    device = dev_reg.async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={connection},
        identifiers={(DOMAIN, mac)},
        manufacturer="Lüftungsknoten",
        model="Knoten",
        name=node.name,
        sw_version=node.sw_version,
        via_device_id=node.device_id,
    )
    _mirror(dev_reg, node.device_id, device.id)
    _async_adopt_entities(hass, entry, node.device_id, device.id)

    @callback
    def device_updated(event: Event) -> None:
        if event.data["action"] != "update" or not set(_MIRRORED) & set(event.data["changes"]):
            return
        source = event.data["device_id"]
        if source == device.id:
            if (current := discover_nodes(hass).get(mac)) is not None:
                _mirror(dev_reg, source, current.device_id)
        elif (changed := dev_reg.async_get(source)) is not None and connection in changed.connections:
            _mirror(dev_reg, source, device.id)

    entry.async_on_unload(hass.bus.async_listen(dr.EVENT_DEVICE_REGISTRY_UPDATED, device_updated))


@callback
def _mirror(dev_reg: dr.DeviceRegistry, source_id: str, target_id: str) -> None:
    source, target = dev_reg.async_get(source_id), dev_reg.async_get(target_id)
    if source is None or target is None:
        return
    changes = {key: getattr(source, key) for key in _MIRRORED if getattr(source, key) != getattr(target, key)}
    if changes:
        dev_reg.async_update_device(target_id, **changes)


@callback
def _async_adopt_entities(hass: HomeAssistant, entry: ConfigEntry, esphome_id: str, own_id: str) -> None:
    """Entitäten des Knotens an seinem Gerät unter "Lüftungsknoten" zeigen.

    Sie gehören weiter ESPHome, nur die Zuordnung zum Gerät ändert sich; Entity-ID und Verlauf bleiben.
    ESPHome ordnet sie bei jedem Laden wieder seinem Gerät zu, deshalb wird danach erneut verschoben.
    """
    ent_reg = er.async_get(hass)
    pending: CALLBACK_TYPE | None = None

    @callback
    def move(source_id: str, target_id: str) -> None:
        for entity in er.async_entries_for_device(ent_reg, source_id, include_disabled_entities=True):
            if entity.platform == ESPHOME_DOMAIN:
                ent_reg.async_update_entity(entity.entity_id, device_id=target_id)

    @callback
    def adopt(_now: datetime) -> None:
        nonlocal pending
        pending = None
        move(esphome_id, own_id)

    @callback
    def schedule() -> None:
        # Verzögert: Eine Entität, die gerade angelegt wird, bemerkt die Änderung sonst nicht
        nonlocal pending
        if pending is None:
            pending = async_call_later(hass, _ADOPT_DELAY, adopt)

    @callback
    def entity_updated(event: Event) -> None:
        if event.data["action"] == "remove":
            return
        entity = ent_reg.async_get(event.data["entity_id"])
        if entity is not None and entity.device_id == esphome_id and entity.platform == ESPHOME_DOMAIN:
            schedule()

    @callback
    def give_back() -> None:
        """Beim Entladen zurückgeben, sonst träfe Deaktivieren oder Löschen dieses Eintrags die Entitäten."""
        unsubscribe()
        if pending is not None:
            pending()
        if dr.async_get(hass).async_get(esphome_id) is not None:
            move(own_id, esphome_id)

    move(esphome_id, own_id)
    unsubscribe = hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, entity_updated)
    entry.async_on_unload(give_back)
