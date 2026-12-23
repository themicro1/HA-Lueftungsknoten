"""Config Flow und Options Flow."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lueftungsknoten.const import (
    CONF_NODES,
    CONF_OUTDOOR_HUMIDITY,
    CONF_OUTDOOR_TEMPERATURE,
    CONF_PRESENCE,
    CONF_ROOM_HUMIDITY,
    CONF_ROOM_TEMPERATURE,
    DOMAIN,
)

from .conftest import add_node, setup_integration

MAC_A = "aa:bb:cc:00:00:01"


async def test_user_flow(hass: HomeAssistant) -> None:
    """Einrichtung mit Außenluft-Quellen; zweite Einrichtung wird abgelehnt."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_OUTDOOR_TEMPERATURE: "sensor.outdoor_t", CONF_OUTDOOR_HUMIDITY: "sensor.outdoor_rh"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.options[CONF_OUTDOOR_TEMPERATURE] == "sensor.outdoor_t"
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT


def _thermostat(hass: HomeAssistant, area_id: str) -> tuple[str, str]:
    entry = MockConfigEntry(domain="test")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("test", "thermo")}, name="Thermostat"
    )
    dr.async_get(hass).async_update_device(device.id, area_id=area_id)
    ent_reg = er.async_get(hass)
    t = ent_reg.async_get_or_create(
        "sensor", "test", "t", device_id=device.id, original_device_class="temperature", config_entry=entry
    )
    h = ent_reg.async_get_or_create(
        "sensor", "test", "h", device_id=device.id, original_device_class="humidity", config_entry=entry
    )
    light = ent_reg.async_get_or_create("light", "test", "l", device_id=device.id, config_entry=entry)
    return t.entity_id, h.entity_id, light.entity_id


async def test_options_node_with_suggestion(hass: HomeAssistant) -> None:
    """Knoten ohne Raumsensor: Vorschlag aus dem Bereich, speichern, Validierung."""
    area = ar.async_get(hass).async_create("Raum X")
    temp, hum, light = _thermostat(hass, area.id)
    add_node(hass, "x-1-lueftung-000001", MAC_A, area_id=area.id)
    entry = await setup_integration(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "node"})
    assert result["step_id"] == "node"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"node": MAC_A})
    assert result["step_id"] == "node_settings"
    suggested = {str(key): key.description.get("suggested_value") for key in result["data_schema"].schema}
    assert suggested[CONF_ROOM_TEMPERATURE] == temp
    assert suggested[CONF_ROOM_HUMIDITY] == hum
    assert suggested[CONF_PRESENCE] == [light]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ROOM_TEMPERATURE: temp}
    )
    assert result["errors"] == {"base": "pair_incomplete"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ROOM_TEMPERATURE: temp, CONF_ROOM_HUMIDITY: hum, CONF_PRESENCE: [light]}
    )
    assert result["type"] is FlowResultType.MENU
    # sofort gespeichert, auch wenn das Fenster jetzt geschlossen wird
    hass.config_entries.options.async_abort(result["flow_id"])
    await hass.async_block_till_done()
    assert entry.options[CONF_NODES][MAC_A] == {
        CONF_PRESENCE: [light],
        CONF_ROOM_TEMPERATURE: temp,
        CONF_ROOM_HUMIDITY: hum,
    }
    assert entry.options[CONF_OUTDOOR_TEMPERATURE] == "sensor.outdoor_t"


async def test_options_node_with_own_sensor(hass: HomeAssistant) -> None:
    """Knoten mit eigenem Sensor: Ersatzquelle wählbar, nur nicht der Knoten selbst."""
    area = ar.async_get(hass).async_create("Raum X")
    temp, hum, _light = _thermostat(hass, area.id)
    node = add_node(hass, "x-1-lueftung-000001", MAC_A, room_sensor=True, area_id=area.id)
    entry = await setup_integration(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "node"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"node": MAC_A})
    assert result["step_id"] == "node_own_sensor"
    suggested = {str(key): key.description.get("suggested_value") for key in result["data_schema"].schema}
    assert suggested[CONF_ROOM_TEMPERATURE] == temp
    assert suggested[CONF_ROOM_HUMIDITY] == hum

    own = {CONF_ROOM_TEMPERATURE: node.eid("Raumtemperatur"), CONF_ROOM_HUMIDITY: node.eid("Luftfeuchte")}
    result = await hass.config_entries.options.async_configure(result["flow_id"], own)
    assert result["errors"] == {"base": "own_device"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_ROOM_TEMPERATURE: temp, CONF_ROOM_HUMIDITY: hum}
    )
    assert result["type"] is FlowResultType.MENU
    await hass.async_block_till_done()
    assert entry.options[CONF_NODES][MAC_A][CONF_ROOM_TEMPERATURE] == temp


async def test_every_page_saves(hass: HomeAssistant) -> None:
    """Mehrere Seiten in einem Dialog: jede wirkt sofort, die Integration läuft danach weiter."""
    add_node(hass, "x-1-lueftung-000001", MAC_A)
    entry = await setup_integration(hass)
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    for presence in (["light.a"], ["light.b"]):
        result = await flow.async_configure(result["flow_id"], {"next_step_id": "node"})
        result = await flow.async_configure(result["flow_id"], {"node": MAC_A})
        result = await flow.async_configure(result["flow_id"], {CONF_PRESENCE: presence})
        await hass.async_block_till_done()
        assert entry.options[CONF_NODES][MAC_A][CONF_PRESENCE] == presence
        assert entry.runtime_data.entry.options[CONF_NODES][MAC_A][CONF_PRESENCE] == presence
        assert entry.runtime_data._presence_map == {presence[0]: {MAC_A}}
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "outdoor"})
    result = await flow.async_configure(result["flow_id"], {CONF_OUTDOOR_TEMPERATURE: "sensor.neu"})
    await hass.async_block_till_done()
    assert entry.options[CONF_OUTDOOR_TEMPERATURE] == "sensor.neu"
    saved = dict(entry.options)
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "done"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert dict(entry.options) == saved
