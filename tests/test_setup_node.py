"""Knoten über die Integration einrichten (Firmware ab 2.12.0)."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.lueftungsknoten.config_flow import MENU, NODE_MENU, OFFLINE_MENU
from custom_components.lueftungsknoten.diagnostics import async_get_config_entry_diagnostics
from custom_components.lueftungsknoten.node_config import FORMS

from .conftest import FakeNode, add_node, node_entry, setup_integration

MAC_A = "aa:bb:cc:00:00:01"
MAC_B = "aa:bb:cc:00:00:02"
RESTART_KEYS = {"typ", "sht45", "scd41", "sgp41", "sps30"}


class FakeSettings:
    """Aktionen ``konfiguration``, ``einstellen`` und ``kommando`` eines Knotens."""

    def __init__(self, hass: HomeAssistant, node: FakeNode, **values: Any) -> None:
        """Dienste registrieren."""
        self.values: dict[str, Any] = {
            "name": "",
            "zone": 0,
            "zone_name": "",
            "adresse": 0,
            "typ": 0,
            **dict.fromkeys(("sht45", "scd41", "sgp41", "sps30"), 0),
        }
        for form in FORMS.values():
            for setting in form.values():
                self.values[setting.key] = False if setting.boolean else 0 if setting.options else 1.0
        self.values["ntc1_abgleich"] = 0.10000000149
        self.values.update(values)
        self.written: list[dict[str, Any]] = []
        self.commands: list[str] = []
        self.reject: dict[str, str] | None = None
        self.offline = False
        slug = node.name.replace("-", "_")
        for action, handler, response in (
            ("konfiguration", self._read, SupportsResponse.ONLY),
            ("einstellen", self._write, SupportsResponse.ONLY),
            ("kommando", self._command, SupportsResponse.NONE),
        ):
            hass.services.async_register("esphome", f"{slug}_{action}", handler, supports_response=response)

    async def _read(self, call: ServiceCall) -> dict[str, Any]:
        if self.offline:
            raise HomeAssistantError("weg")
        return {
            "format": 1,
            "werte": dict(self.values),
            "grenzen": {"ntc1_abgleich": [-5, 5, 0.10000000149], "adresse": [0, 14, 1]},
            "sensoren": {"sht45": {"gefunden": True, "an": False}},
            "vorschlag_typ": 2,
            "neustart_noetig": False,
        }

    async def _write(self, call: ServiceCall) -> dict[str, Any]:
        new = json.loads(call.data["werte"])
        if self.reject:
            return {"format": 1, "ok": False, "fehler": self.reject, "neustart_noetig": False}
        assert set(new) <= set(self.values)
        restart = any(self.values[k] != v for k, v in new.items() if k in RESTART_KEYS)
        self.values.update(new)
        self.written.append(new)
        return {"format": 1, "ok": True, "fehler": {}, "neustart_noetig": restart}

    async def _command(self, call: ServiceCall) -> None:
        self.commands.append(call.data["befehl"])


async def _open(hass: HomeAssistant, mac: str, step: str) -> dict[str, Any]:
    flow = hass.config_entries.options
    result = await flow.async_init(node_entry(hass, mac).entry_id)
    assert (result["type"], result["step_id"]) == (FlowResultType.MENU, "node_menu"), result
    return await flow.async_configure(result["flow_id"], {"next_step_id": step})


def _suggested(result: dict[str, Any]) -> dict[str, Any]:
    return {str(k): (k.description or {}).get("suggested_value") for k in result["data_schema"].schema}


async def test_new_node(hass: HomeAssistant) -> None:
    """Neuer Knoten: Vorschläge, belegte Adresse, Speichern, Neustart, Name in HA."""
    a = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0", role="Nicht konfiguriert")
    b = add_node(hass, "lueftung-000002", MAC_B, version="2.12.0")
    new = FakeSettings(hass, a)
    FakeSettings(hass, b, zone=0, zone_name="Keller", adresse=1, typ=1)
    await setup_integration(hass)

    result = await _open(hass, MAC_A, "identity")
    assert result["description_placeholders"]["found"] == "SHT45"
    assert result["description_placeholders"]["suggestion"] == "Twin"
    suggested = _suggested(result)
    assert (suggested["type"], suggested["sht45"], suggested["scd41"]) == ("twin", "auto", "auto")

    data = {
        "name": " D 4 ",
        "zone": "keller",
        "address": 1.0,
        "type": "twin",
        "sht45": "on",
        "scd41": "off",
        "sgp41": "off",
        "sps30": "off",
    }
    flow = hass.config_entries.options
    result = await flow.async_configure(result["flow_id"], data)
    assert result["errors"] == {"address": "address_taken"}
    assert not new.written
    result = await flow.async_configure(result["flow_id"], {**data, "address": 2})
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "node_offline"  # startet neu
    assert node_entry(hass, MAC_A).title == "D 4"
    assert new.written == [
        {
            "name": "D 4",
            "zone": 0,
            "zone_name": "Keller",
            "adresse": 2,
            "typ": 2,
            "sht45": 1,
            "scd41": 2,
            "sgp41": 2,
            "sps30": 2,
        }
    ]
    assert new.commands == ["neustart"]
    assert dr.async_get(hass).async_get(a.device_id).name_by_user == "D 4"


async def test_new_zone(hass: HomeAssistant) -> None:
    """Neue Zone bekommt eine freie Kennung, aber nur wenn alle Knoten antworten."""
    a = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0")
    b = add_node(hass, "lueftung-000002", MAC_B, version="2.12.0")
    first = FakeSettings(hass, a, name="A", zone=1, adresse=3, typ=1)
    other = FakeSettings(hass, b, zone=2, zone_name="Dach", adresse=4, typ=1)
    await setup_integration(hass)
    result = await _open(hass, MAC_A, "identity")
    suggested = _suggested(result)
    assert (suggested["zone"], suggested["address"], suggested["type"]) == ("Oben", 3, "single")
    flow = hass.config_entries.options
    # Adressen gelten im ganzen Haus, nicht je Zone
    result = await flow.async_configure(result["flow_id"], {**suggested, "address": 4})
    assert result["errors"] == {"address": "address_taken"}
    data = {**suggested, "zone": "Anbau"}
    other.offline = True
    result = await flow.async_configure(result["flow_id"], data)
    assert result["errors"] == {"zone": "nodes_offline"}
    other.offline = False
    result = await flow.async_configure(result["flow_id"], data)
    # ohne Änderung an Typ und Sensoren kein Neustart, weiter im Menü des Knotens
    assert result["step_id"] == "node_menu"
    assert first.values["zone"] == 3
    assert first.values["zone_name"] == "Anbau"
    assert first.commands == []


async def test_older_firmware_blocks_address(hass: HomeAssistant) -> None:
    """Adresse eines Knotens mit älterer Firmware gilt auch als belegt."""
    a = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0")
    b = add_node(hass, "x-2-lueftung-000002", MAC_B, version="2.10.2", zone="Oben")
    hass.states.async_set(b.eid("Adresse"), "14.0")
    FakeSettings(hass, a, name="A", zone=1, adresse=3, typ=1)
    await setup_integration(hass)
    result = await _open(hass, MAC_A, "identity")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**_suggested(result), "address": 14}
    )
    assert result["errors"] == {"address": "address_taken"}


async def test_settings_forms(hass: HomeAssistant) -> None:
    """Alle Formulare: Werte lesen und unverändert zurückschreiben; Ablehnung bleibt sichtbar."""
    a = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0")
    node = FakeSettings(hass, a, name="A", adresse=3, typ=2, beschlagschutz=1)
    await setup_integration(hass)
    flow = hass.config_entries.options
    for step, form in FORMS.items():
        before = dict(node.values)
        result = await _open(hass, MAC_A, step)
        assert result["step_id"] == step
        suggested = _suggested(result)
        assert set(suggested) == set(form)
        result = await flow.async_configure(result["flow_id"], suggested)
        assert result["step_id"] == "node_menu"
        assert set(node.written[-1]) == {s.key for s in form.values()}
        assert node.values == {**before, "ntc1_abgleich": 0.1}

    result = await _open(hass, MAC_A, "calibration")
    node.reject = {"ntc1_abgleich": "außerhalb des Bereichs"}
    result = await flow.async_configure(result["flow_id"], {**_suggested(result), "ntc_1": 2})
    assert result["errors"] == {"base": "write_failed"}
    assert "außerhalb" in result["description_placeholders"]["error"]
    assert _suggested(result)["ntc_1"] == 2


async def test_single_hides_second_fan(hass: HomeAssistant) -> None:
    """Single: keine Felder für den zweiten Lüfter."""
    a = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0")
    FakeSettings(hass, a, name="A", adresse=3, typ=1)
    await setup_integration(hass)
    result = await _open(hass, MAC_A, "calibration")
    assert {"ntc_3", "ntc_4", "swap_2"}.isdisjoint(_suggested(result))


async def test_commands_and_errors(hass: HomeAssistant) -> None:
    """Erkennen/Neustart; nicht erreichbarer Knoten: nur Raumwerte, bis er wieder antwortet."""
    a = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0")
    node = FakeSettings(hass, a, name="A", adresse=3, typ=1)
    await setup_integration(hass)
    assert (await _open(hass, MAC_A, "identify"))["step_id"] == "node_menu"
    assert (await _open(hass, MAC_A, "restart"))["step_id"] == "node_offline"
    assert node.commands == ["erkennen", "neustart"]
    node.offline = True
    flow = hass.config_entries.options
    result = await flow.async_init(node_entry(hass, MAC_A).entry_id)
    assert (result["step_id"], result["menu_options"]) == ("node_offline", OFFLINE_MENU)
    node.offline = False
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "node_menu"})
    assert (result["step_id"], result["menu_options"]) == ("node_menu", NODE_MENU)
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "done"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_name_order_and_diagnostics(hass: HomeAssistant) -> None:
    """Gespeicherter Name nur ohne eigenen Namen in HA; Zonen aus den Einstellungen, nach Kennung."""
    a = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0", zone="Oben")
    b = add_node(hass, "lueftung-000002", MAC_B, version="2.12.0", zone="Keller")
    dr.async_get(hass).async_update_device(b.device_id, name_by_user="Eigener Name")
    # nach dem Update: alte Auswahl verwaist, neuer Textsensor
    hass.states.async_set(a.eid("Stockwerk"), "unavailable")
    new_zone = er.async_get(hass).async_get_or_create(
        "sensor", "esphome", f"{MAC_A.upper()}/0/text_sensor/Zone", device_id=a.device_id
    )
    hass.states.async_set(new_zone.entity_id, "Anbau")
    FakeSettings(hass, a, name="A 1", zone=0, zone_name="Anbau", adresse=5, typ=1)
    FakeSettings(hass, b, name="B 1", zone=1, zone_name="Keller", adresse=6, typ=1)
    entry = await setup_integration(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    dev_reg = dr.async_get(hass)
    assert dev_reg.async_get(a.device_id).name_by_user == "A 1"
    assert dev_reg.async_get(b.device_id).name_by_user == "Eigener Name"
    hub = entry.runtime_data
    assert list(hub.zones().values()) == ["Anbau", "Keller"]
    result = await async_get_config_entry_diagnostics(hass, entry)
    first = next(n for n in result["knoten"] if n["mac_ende"] == "000001")
    assert first["adresse"] == 5
    assert first["einstellungen"]["zone_name"] == "Anbau"


def test_translations_complete() -> None:
    """Jedes Feld und jeder Menüpunkt hat in beiden Sprachen einen Text."""
    base = Path(__file__).parent.parent / "custom_components" / "lueftungsknoten"
    for file in ("strings.json", "translations/de.json", "translations/en.json"):
        texts = json.loads((base / file).read_text(encoding="utf-8"))
        steps = texts["options"]["step"]
        assert set(steps["init"]["menu_options"]) == set(MENU)
        assert set(steps["node_menu"]["menu_options"]) == set(NODE_MENU)
        assert set(steps["node_offline"]["menu_options"]) == set(OFFLINE_MENU)
        for step in ("identity", "node_settings", "node_own_sensor"):
            assert texts["config"]["step"][step] == steps[step]
        assert set(texts["config"]["step"]) >= {"user", "node", "confirm"}
        for step, form in FORMS.items():
            assert set(steps[step]["data"]) == set(form)
        assert set(texts["selector"]) == {"node_type", "sensor_mode", "priority"}
        errors = set(
            re.findall(r'FirmwareError\(\s*"(\w+)"', (base / "firmware.py").read_text(encoding="utf-8"))
        )
        assert set(texts["exceptions"]) == errors | {"firmware_nothing_to_do"}


async def test_rename_zone(hass: HomeAssistant) -> None:
    """Umbenennen schreibt den Namen in alle Knoten der Zone; Kennung und Entitäten bleiben."""
    nodes = [
        add_node(hass, f"lueftung-00000{i}", f"aa:bb:cc:00:00:0{i}", version="2.12.0", role=role)
        for i, role in ((1, "Koordinator"), (2, "Teilnehmer"), (3, "Koordinator"))
    ]
    a = FakeSettings(hass, nodes[0], name="A", zone=1, adresse=1, typ=1)
    b = FakeSettings(hass, nodes[1], name="B", zone=1, adresse=2, typ=1)
    c = FakeSettings(hass, nodes[2], name="C", zone=2, zone_name="Anbau", adresse=3, typ=1)
    entry = await setup_integration(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.zones() == {"oben": "Oben", "zone_2": "Anbau"}
    ent_reg = er.async_get(hass)
    before = {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)}

    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "zones"})
    assert result["step_id"] == "zones"
    for name, error in (("anbau", {"zone_name": "zone_exists"}), (" ", {"base": "name_missing"})):
        result = await flow.async_configure(result["flow_id"], {"zone": "Oben", "zone_name": name})
        assert result["errors"] == error
    b.offline = True
    result = await flow.async_configure(result["flow_id"], {"zone": "Oben", "zone_name": "Bus 1"})
    assert result["errors"] == {"base": "zone_nodes_offline"}
    assert not a.written
    b.offline = False
    result = await flow.async_configure(result["flow_id"], {"zone": "Oben", "zone_name": "Bus 1"})
    assert result["type"] is FlowResultType.MENU
    assert a.written == b.written == [{"zone_name": "Bus 1"}]
    assert not c.written
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.zones() == {"oben": "Bus 1", "zone_2": "Anbau"}
    after = {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)}
    assert after == before
    device_id = ent_reg.async_get(before[f"{entry.entry_id}_oben_coordinator"]).device_id
    assert dr.async_get(hass).async_get(device_id).name == "Ventilation zone Bus 1"


async def test_rename_zone_needs_new_firmware(hass: HomeAssistant) -> None:
    """Ein Knoten mit älterer Firmware kann keinen Zonennamen speichern."""
    a = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0")
    add_node(hass, "x-2-lueftung-000002", MAC_B, version="2.11.0", zone="Oben")
    node = FakeSettings(hass, a, name="A", zone=1, adresse=1, typ=1)
    entry = await setup_integration(hass)
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "zones"})
    result = await flow.async_configure(result["flow_id"], {"zone": "Oben", "zone_name": "Bus 1"})
    assert result["errors"] == {"base": "zone_old_firmware"}
    assert not node.written


async def test_no_zone_to_rename(hass: HomeAssistant) -> None:
    """Ohne eingerichteten Knoten gibt es keine Zone."""
    a = add_node(hass, "lueftung-000001", MAC_A, version="2.12.0", role="Nicht konfiguriert")
    FakeSettings(hass, a)
    entry = await setup_integration(hass)
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "zones"})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "no_zones")
