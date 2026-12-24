"""Neue Knoten unter "Entdeckt", ein Eintrag je Knoten, Übernahme aus 0.7."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.config_entries import SOURCE_IGNORE, SOURCE_USER, ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.lueftungsknoten import async_remove_config_entry_device
from custom_components.lueftungsknoten.const import (
    CONF_NODES,
    CONF_OUTDOOR_TEMPERATURE,
    CONF_PRESENCE,
    DOMAIN,
)
from custom_components.lueftungsknoten.diagnostics import async_get_config_entry_diagnostics

from .conftest import add_node, calls_of, node_entry, setup_integration
from .test_setup_node import FakeSettings, _suggested

MAC_A = "aa:bb:cc:00:00:01"
MAC_B = "aa:bb:cc:00:00:02"


async def _settle(hass: HomeAssistant) -> None:
    """Verzögerte Suche nach Knoten abwarten."""
    await hass.async_block_till_done(wait_background_tasks=True)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done(wait_background_tasks=True)


def _offers(hass: HomeAssistant) -> list[dict[str, Any]]:
    return hass.config_entries.flow.async_progress_by_handler(DOMAIN)


def _device(hass: HomeAssistant, mac: str) -> dr.DeviceEntry:
    """Gerät des Knotens unter "Lüftungsknoten"."""
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), node_entry(hass, mac).entry_id)
    return device


async def test_discovered_node(hass: HomeAssistant) -> None:
    """Neuer Knoten: angeboten, bis dahin nicht angeschrieben; Bereich, Einrichtung, Raumwerte, Gerät."""
    hass.states.async_set("light.a", "on")
    entry = await setup_integration(hass)
    assert not _offers(hass)

    node = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0", role="Nicht konfiguriert")
    await _settle(hass)
    assert not _offers(hass)  # Aktionen zum Einrichten noch nicht angemeldet
    settings = FakeSettings(hass, node)
    await _settle(hass)
    (offer,) = _offers(hass)
    assert offer["context"]["title_placeholders"] == {"name": "LUEFTUNG 000001"}
    assert offer["step_id"] == "confirm"
    await _settle(hass)
    assert len(_offers(hass)) == 1
    assert entry.runtime_data.nodes == {}
    assert node.calls == []

    area = ar.async_get(hass).async_create("Raum X")
    flow = hass.config_entries.flow
    settings.offline = True
    result = await flow.async_configure(offer["flow_id"], {"area": area.id})
    assert result["errors"] == {"base": "node_failed"}
    settings.offline = False
    result = await flow.async_configure(offer["flow_id"], {"area": area.id})
    assert result["step_id"] == "identity"
    result = await flow.async_configure(offer["flow_id"], {**_suggested(result), "name": "D 4"})
    assert result["step_id"] == "node_settings"
    assert settings.values["name"] == "D 4"
    assert settings.commands == ["neustart"]
    result = await flow.async_configure(offer["flow_id"], {CONF_PRESENCE: ["light.a"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    created = result["result"]
    assert (created.title, created.unique_id) == ("D 4", MAC_A)
    await _settle(hass)
    assert not _offers(hass)
    assert created.state is ConfigEntryState.LOADED
    assert set(entry.runtime_data.nodes) == {MAC_A}
    assert calls_of(node, "anwesenheit") == [{"anwesend": True}]
    device = _device(hass, MAC_A)
    assert (device.name_by_user, device.area_id) == ("D 4", area.id)
    assert dr.async_get(hass).async_get(node.device_id).area_id == area.id


async def test_older_firmware_offered(hass: HomeAssistant) -> None:
    """Unter 2.12.0 richtet man den Knoten am Gerät ein: hier nur Bereich und Raumwerte."""
    add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.11.0")
    await setup_integration(hass, add_nodes=False)
    await _settle(hass)
    (offer,) = _offers(hass)
    flow = hass.config_entries.flow
    result = await flow.async_configure(offer["flow_id"], {})
    assert result["step_id"] == "node_settings"
    result = await flow.async_configure(offer["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_ignore_add_and_delete(hass: HomeAssistant) -> None:
    """Ignorierter Knoten bleibt weg, lässt sich von Hand hinzufügen; gelöschter wird wieder angeboten."""
    node = add_node(hass, "x-1-lueftung-000001", MAC_A)
    entry = await setup_integration(hass, add_nodes=False)
    await _settle(hass)
    assert len(_offers(hass)) == 1
    flow = hass.config_entries.flow
    await flow.async_init(
        DOMAIN, context={"source": SOURCE_IGNORE}, data={"unique_id": MAC_A, "title": "Knoten"}
    )
    await entry.runtime_data._async_rediscover()
    await _settle(hass)
    assert not _offers(hass)
    assert entry.runtime_data.nodes == {}

    result = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["step_id"] == "node"
    result = await flow.async_configure(result["flow_id"], {"node": MAC_A})
    assert result["step_id"] == "confirm"
    result = await flow.async_configure(result["flow_id"], {})
    result = await flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await _settle(hass)
    assert set(entry.runtime_data.nodes) == {MAC_A}
    assert not await async_remove_config_entry_device(hass, node_entry(hass, MAC_A), _device(hass, MAC_A))

    await hass.config_entries.async_remove(result["result"].entry_id)
    await _settle(hass)
    assert entry.runtime_data.nodes == {}
    assert len(_offers(hass)) == 1
    # das ESPHome-Gerät samt Entitäten bleibt
    assert dr.async_get(hass).async_get(node.device_id) is not None
    assert hass.states.get(node.eid("Busrolle")) is not None


@pytest.mark.parametrize("connected", [True, False])
async def test_import_from_house_entry(hass: HomeAssistant, connected: bool) -> None:
    """0.7: Knoten im Eintrag des Hauses. Jeder bekommt einen eigenen, ohne Nachfrage und ohne Verlust."""
    hass.states.async_set("light.a", "on")
    a = add_node(hass, "lueftung-000001", MAC_A)
    add_node(hass, "lueftung-000002", MAC_B)
    if not connected:
        for entity_id in a.entity_ids.values():
            hass.states.async_set(entity_id, "unavailable")
    house = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DOMAIN,
        options={
            CONF_OUTDOOR_TEMPERATURE: "sensor.outdoor_t",
            CONF_NODES: {MAC_A: {CONF_PRESENCE: ["light.a"]}},
        },
    )
    house.add_to_hass(hass)
    ent_reg = er.async_get(hass)
    old = ent_reg.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{house.entry_id}_unten_coordinator",
        suggested_object_id="mein_koordinator",
        config_entry=house,
    )
    esphome = {e.entity_id for e in er.async_entries_for_device(ent_reg, a.device_id)}

    assert await hass.config_entries.async_setup(house.entry_id)
    await _settle(hass)
    assert dict(house.options) == {CONF_OUTDOOR_TEMPERATURE: "sensor.outdoor_t"}
    assert dict(node_entry(hass, MAC_A).options) == {CONF_PRESENCE: ["light.a"]}
    assert dict(node_entry(hass, MAC_B).options) == {}
    assert node_entry(hass, MAC_A).title == "LUEFTUNG 000001"
    assert not _offers(hass)
    assert set(house.runtime_data.nodes) == {MAC_A, MAC_B}
    assert hass.states.get(old.entity_id).state != "unavailable"
    devices = {a.device_id, _device(hass, MAC_A).id}
    entities = [e for i in devices for e in er.async_entries_for_device(ent_reg, i)]
    assert {e.entity_id for e in entities if e.platform == "esphome"} == esphome
    assert bool(calls_of(a, "anwesenheit")) is connected

    # noch einmal starten: nichts doppelt
    assert await hass.config_entries.async_reload(house.entry_id)
    await _settle(hass)
    assert len(hass.config_entries.async_entries(DOMAIN)) == 3


async def test_area_and_name_follow(hass: HomeAssistant) -> None:
    """Bereich und Name gelten für das Gerät bei ESPHome und das bei Lüftungsknoten."""
    node = add_node(hass, "x-1-lueftung-000001", MAC_A)
    await setup_integration(hass)
    dev_reg = dr.async_get(hass)
    areas = [ar.async_get(hass).async_create(name) for name in ("Raum X", "Raum Y")]
    dev_reg.async_update_device(node.device_id, area_id=areas[0].id, name_by_user="D 4")
    await hass.async_block_till_done()
    assert (_device(hass, MAC_A).area_id, _device(hass, MAC_A).name_by_user) == (areas[0].id, "D 4")
    dev_reg.async_update_device(_device(hass, MAC_A).id, area_id=areas[1].id)
    await hass.async_block_till_done()
    assert dev_reg.async_get(node.device_id).area_id == areas[1].id


async def test_node_diagnostics(hass: HomeAssistant) -> None:
    """Der Download am Knoten enthält nur diesen Knoten."""
    add_node(hass, "x-1-lueftung-000001", MAC_A)
    add_node(hass, "x-2-lueftung-000002", MAC_B)
    house = await setup_integration(hass, nodes={MAC_A: {CONF_PRESENCE: ["light.a"]}})
    result = await async_get_config_entry_diagnostics(hass, node_entry(hass, MAC_A))
    assert [n["mac_ende"] for n in result["knoten"]] == ["000001"]
    assert result["knoten"][0]["optionen"] == {CONF_PRESENCE: ["light.a"]}
    await hass.config_entries.async_unload(house.entry_id)
    result = await async_get_config_entry_diagnostics(hass, node_entry(hass, MAC_A))
    assert result["haus"] == "nicht geladen"


async def test_missing_esphome_device(hass: HomeAssistant) -> None:
    """Knoten in ESPHome gelöscht: Eintrag wartet, "Konfigurieren" sagt es."""
    await setup_integration(hass)
    entry = MockConfigEntry(domain=DOMAIN, unique_id=MAC_A, data={"mac": MAC_A})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "node_gone")


@pytest.mark.skipif(not hasattr(dr.DeviceEntry, "config_entry_id"), reason="ein gemeinsames Gerät je Knoten")
@pytest.mark.parametrize("end", ["disable", "remove"])
async def test_entities_at_own_device(hass: HomeAssistant, end: str) -> None:
    """Alle Entitäten am Gerät unter "Lüftungsknoten", auch nach einem Neustart von ESPHome."""
    hass.states.async_set("sensor.outdoor_t", "5")
    hass.states.async_set("sensor.outdoor_rh", "70")
    node = add_node(hass, "x-1-lueftung-000001", MAC_A, room_sensor=True)
    ent_reg = er.async_get(hass)
    before = {e.id: e.entity_id for e in er.async_entries_for_device(ent_reg, node.device_id)}
    house = await setup_integration(hass)

    def at(device_id: str) -> dict[str, str]:
        found = er.async_entries_for_device(ent_reg, device_id, include_disabled_entities=True)
        assert all(e.disabled_by is None for e in found)
        return {e.id: e.entity_id for e in found if e.platform == "esphome"}

    await _settle(hass)
    own = _device(hass, MAC_A).id
    assert at(own) == before
    assert at(node.device_id) == {}
    found = house.runtime_data.nodes[MAC_A]
    assert found.device_id == node.device_id
    assert found.owns(hass, node.eid("Raumtemperatur"))
    assert found.available(hass)
    assert calls_of(node, "aussenluft")

    # ESPHome lädt neu und ordnet eine Entität wieder seinem Gerät zu
    entry = ent_reg.async_get(node.eid("Busrolle"))
    esphome = hass.config_entries.async_entries("esphome")[0]
    ent_reg.async_get_or_create(
        "sensor", "esphome", entry.unique_id, config_entry=esphome, device_id=node.device_id
    )
    assert len(at(node.device_id)) == 1
    await _settle(hass)
    assert at(own) == before

    entry_id = node_entry(hass, MAC_A).entry_id
    if end == "remove":
        await hass.config_entries.async_remove(entry_id)
    else:
        await hass.config_entries.async_set_disabled_by(entry_id, ConfigEntryDisabler.USER)
    await _settle(hass)
    assert at(node.device_id) == before
    assert set(house.runtime_data.nodes) == set()
