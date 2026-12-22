"""Anbindung an Raumeigenschaften, mit nachgebildeter API (ohne die echte Integration)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
import sys
from types import ModuleType, SimpleNamespace
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, entity_registry as er, issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.lueftungsknoten.websocket import build_overview

from .conftest import add_node, calls_of, setup_integration

SIGNAL = "ha_room_properties_updated"


@dataclass(frozen=True)
class SourceElement:
    """Wie api.SourceElement von Raumeigenschaften."""

    key: str
    type: str
    area_ids: tuple[str, ...] = ()
    name: str | None = None
    values: dict[str, Any] = field(default_factory=dict)
    scope: str = "room"
    confidence: str = "certain"
    label: str = ""
    members: tuple[str, ...] = ()


class FakeResult:
    """Wie api.Result: Werte unter den erfragten Namen."""

    def __init__(self, title: str, values: dict[str, Any]) -> None:
        self.title = title
        self.values = values

    def get(self, name: str, default: Any = None) -> Any:
        return self.values.get(name, default)


class FakeApi(ModuleType):
    """Nachgebildetes ``custom_components.ha_room_properties.api`` (API_VERSION 2)."""

    API_VERSION_CURRENT = 4
    API_VERSION_COMPATIBLE = 3
    SIGNAL_UPDATED = SIGNAL
    SourceElement = SourceElement

    def __init__(self) -> None:
        super().__init__("custom_components.ha_room_properties.api")
        self.elements: dict[tuple[str, str], list[FakeResult]] = {}
        self.sources: dict[str, Callable[[HomeAssistant], list[SourceElement]]] = {}
        self.changed: list[str] = []

    def is_loaded(self, hass: HomeAssistant) -> bool:
        return True

    def register_source(self, hass, key, name, get_elements):
        self.sources[key] = get_elements
        return lambda: self.sources.pop(key, None)

    def source_changed(self, hass, key) -> None:
        self.changed.append(key)

    def query(
        self, hass, element_type=None, fields=None, *, area_id=None, element_id=None, include_shared=True
    ):
        return [
            FakeResult(r.title, {f: r.values.get(f) for f in fields or r.values})
            for r in self.elements.get((element_type, area_id), [])
        ]

    def add(self, element_type: str, area_id: str, **values: Any) -> None:
        self.elements.setdefault((element_type, area_id), []).append(FakeResult("t", values))


@pytest.fixture
def fake_api(monkeypatch) -> FakeApi:
    """Raumeigenschaften ist installiert und geladen."""
    api = FakeApi()
    package = ModuleType("custom_components.ha_room_properties")
    package.api = api  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "custom_components.ha_room_properties", package)
    monkeypatch.setitem(sys.modules, "custom_components.ha_room_properties.api", api)
    return api


def _window(name: str, contacts: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "kind": "window",
        "contacts": tuple(contacts),
        "covers": ("cover.c",),
        "actuators": (),
    }


async def test_room_values_from_thermostat(hass: HomeAssistant, fake_api: FakeApi) -> None:
    """Ohne eigene Auswahl kommen die Raumwerte vom Thermostat des Bereichs."""
    area = ar.async_get(hass).async_create("Raum A").id
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 20.6, "current_humidity": 46})
    fake_api.add("climate", area, climate_entity="climate.group_a")
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area)
    await setup_integration(hass)
    assert calls_of(node, "raumwerte") == [{"temperatur": 20.6, "feuchte": 46.0}]

    # Änderung am Thermostat wird nachgesendet
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 22.0, "current_humidity": 46})
    await hass.async_block_till_done()
    node.calls.clear()
    hub = hass.config_entries.async_entries("lueftungsknoten")[0].runtime_data
    await hub.async_send(force=False)
    assert calls_of(node, "raumwerte") == [{"temperatur": 22.0, "feuchte": 46.0}]


async def test_climate_of_the_node_itself_is_no_source(hass: HomeAssistant, fake_api: FakeApi) -> None:
    """Mit eigenem Sensor vom Thermostat; hängt die climate-Entität am Knoten selbst, wird nichts gesendet."""
    area = ar.async_get(hass).async_create("Raum A").id
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area, room_sensor=True)
    climate = er.async_get(hass).async_get_or_create("climate", "test", "c").entity_id
    hass.states.async_set(climate, "auto", {"current_temperature": 20.6, "current_humidity": 46})
    fake_api.add("climate", area, climate_entity=climate)
    entry = await setup_integration(hass)
    assert calls_of(node, "raumwerte") == [{"temperatur": 20.6, "feuchte": 46.0}]

    er.async_get(hass).async_update_entity(climate, device_id=node.device_id)
    node.calls.clear()
    await entry.runtime_data.async_send(force=True)
    assert calls_of(node, "raumwerte") == []


async def test_thermostat_passing_on_own_value_is_no_source(hass: HomeAssistant, fake_api: FakeApi) -> None:
    """Reicht ein fremdes Thermostat den Messwert des Knotens weiter, gehen beide Werte als unbekannt raus."""
    area = ar.async_get(hass).async_create("Raum A").id
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area, room_sensor=True)
    fake_api.add("climate", area, climate_entity="climate.group_a")
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 22.1, "current_humidity": 46})
    entry = await setup_integration(hass)
    own = entry.runtime_data.nodes["aa:00:00:00:00:01"].entity_id("room_humidity")

    hass.states.async_set(own, "54.8625183105469")
    passed_on = {"current_temperature": 22.1, "current_humidity": 54.8625183105469}
    hass.states.async_set("climate.group_a", "auto", passed_on)
    node.calls.clear()
    await entry.runtime_data.async_send(force=True)
    assert calls_of(node, "raumwerte") == [{"temperatur": -999.0, "feuchte": -999.0}]

    # Gleiche gerundete Werte zweier Sensoren sind Zufall
    hass.states.async_set(own, "46.0")
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 22.1, "current_humidity": 46})
    node.calls.clear()
    await entry.runtime_data.async_send(force=True)
    assert calls_of(node, "raumwerte") == [{"temperatur": 22.1, "feuchte": 46.0}]


async def test_own_choice_beats_room_properties(hass: HomeAssistant, fake_api: FakeApi) -> None:
    """Eine Auswahl im Options-Flow gilt vor Raumeigenschaften."""
    area = ar.async_get(hass).async_create("Raum A").id
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 20.6, "current_humidity": 46})
    hass.states.async_set("sensor.t", "19.0")
    hass.states.async_set("sensor.rh", "50")
    fake_api.add("climate", area, climate_entity="climate.group_a")
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area)
    await setup_integration(
        hass, nodes={"aa:00:00:00:00:01": {"room_temperature": "sensor.t", "room_humidity": "sensor.rh"}}
    )
    assert calls_of(node, "raumwerte") == [{"temperatur": 19.0, "feuchte": 50.0}]


async def test_windows_in_overview(hass: HomeAssistant, fake_api: FakeApi) -> None:
    """Fenster des Raums mit offen/gekippt erscheinen in der Übersicht; Kontakt ändert sie."""
    area = ar.async_get(hass).async_create("Raum A").id
    hass.states.async_set("binary_sensor.w1", "off")
    hass.states.async_set("sensor.w2", "tilted")
    fake_api.add("window", area, **_window("W1", ["binary_sensor.w1"]))
    fake_api.add("window", area, **_window("W2", ["sensor.w2"]))
    add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area)
    await setup_integration(hass)
    data = build_overview(hass)
    assert data["room_properties"] is True
    room = data["floors"][0]["nodes"][0]["room"]
    assert [(w["name"], w["open"], w["tilted"]) for w in room["windows"]] == [
        ("W1", False, False),
        ("W2", True, True),
    ]
    assert room["windows_open"] == 1
    hass.states.async_set("binary_sensor.w1", "on")
    await hass.async_block_till_done()
    assert build_overview(hass)["floors"][0]["nodes"][0]["room"]["windows_open"] == 2


async def test_update_signal_reads_again(hass: HomeAssistant, fake_api: FakeApi) -> None:
    """Ändert sich Raumeigenschaften, werden die Raumdaten neu gelesen."""
    area = ar.async_get(hass).async_create("Raum A").id
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area)
    await setup_integration(hass)
    assert calls_of(node, "raumwerte") == []
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 21.0, "current_humidity": 40})
    fake_api.add("climate", area, climate_entity="climate.group_a")
    async_dispatcher_send(hass, SIGNAL, SimpleNamespace(types={"climate"}, area_ids={area}))
    await hass.async_block_till_done()
    # Änderungen werden höchstens alle 30 s gesendet
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert calls_of(node, "raumwerte") == [{"temperatur": 21.0, "feuchte": 40.0}]


async def test_nodes_offered_as_ventilation(hass: HomeAssistant, fake_api: FakeApi) -> None:
    """Je Knoten ein Element Lüftung mit den Entitäten, in denen seine Eigenschaften stehen."""
    area = ar.async_get(hass).async_create("Raum A").id
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area, room_sensor=True)
    entry = await setup_integration(hass)
    get_elements = fake_api.sources["lueftungsknoten"]
    (element,) = get_elements(hass)
    assert element.key == "aa:00:00:00:00:01"
    assert element.type == "ventilation"
    assert element.area_ids == (area,)
    values = element.values
    assert values["system"] == "decentral_pushpull"
    assert values["state_entity"] == node.eid("Zustand")
    assert values["strength_entity"] == node.eid("Lüfterstärke aktuell")
    assert values["problem_entity"] == node.eid("Lüfterfehler")
    assert values["room_logic_entity"] == node.eid("Raumlogik")
    assert values["temperature_entity"] == node.eid("Raumtemperatur")
    assert values["humidity_entity"] == node.eid("Luftfeuchte")
    assert node.eid("Zustand") in element.members
    # Entladen meldet die Quelle ab
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert "lueftungsknoten" not in fake_api.sources


async def test_without_room_properties(hass: HomeAssistant) -> None:
    """Ohne Raumeigenschaften: keine Raumwerte ohne Auswahl, Übersicht ohne Raum."""
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01")
    await setup_integration(hass)
    assert calls_of(node, "raumwerte") == []
    data = build_overview(hass)
    assert data["room_properties"] is False
    assert data["floors"][0]["nodes"][0]["room"] is None


async def test_old_room_properties_is_ignored(
    hass: HomeAssistant, fake_api: FakeApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Raumeigenschaften vor der Abfrage nach Namen (nur API_VERSION 1) wird nicht benutzt."""
    monkeypatch.delattr(FakeApi, "API_VERSION_CURRENT")
    monkeypatch.delattr(FakeApi, "API_VERSION_COMPATIBLE")
    fake_api.API_VERSION = 1
    area = ar.async_get(hass).async_create("Raum A").id
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 20.6, "current_humidity": 46})
    fake_api.add("climate", area, climate_entity="climate.group_a")
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area)
    await setup_integration(hass)
    assert calls_of(node, "raumwerte") == []
    assert fake_api.sources == {}


STORE_KEY = "lueftungsknoten.room_properties"


def _stored_room(area: str) -> dict[str, Any]:
    return {
        "version": 1,
        "minor_version": 1,
        "key": STORE_KEY,
        "data": {"rooms": {area: {"climate_entity": "climate.group_a", "windows": []}}},
    }


async def test_current_differs_warns_and_keeps_working(
    hass: HomeAssistant, fake_api: FakeApi, caplog: pytest.LogCaptureFixture
) -> None:
    """Abweichendes „current“: Warnung (Log, Reparatur), sonst läuft alles normal."""
    fake_api.API_VERSION_CURRENT = 5
    area = ar.async_get(hass).async_create("Raum A").id
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 20.6, "current_humidity": 46})
    fake_api.add("climate", area, climate_entity="climate.group_a")
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area)
    await setup_integration(hass)
    assert calls_of(node, "raumwerte") == [{"temperatur": 20.6, "feuchte": 46.0}]
    assert "lueftungsknoten" in fake_api.sources
    assert "andere API-Version (current 5, erwartet 4)" in caplog.text
    issue = ir.async_get(hass).async_get_issue("lueftungsknoten", "room_properties_api")
    assert issue is not None and issue.translation_key == "room_properties_current_differs"
    assert build_overview(hass)["room_properties_api"] == "current_differs"


async def test_incompatible_uses_stored_values(
    hass: HomeAssistant, fake_api: FakeApi, hass_storage: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    """Anderes „compatible“: API nicht aufrufen, mit gespeicherten Raumdaten weiter, warnen."""
    fake_api.API_VERSION_CURRENT = 6
    fake_api.API_VERSION_COMPATIBLE = 4
    area = ar.async_get(hass).async_create("Raum A").id
    hass_storage[STORE_KEY] = _stored_room(area)
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 21.0, "current_humidity": 44})
    # Was die (inkompatible) API jetzt sagen würde, darf nicht benutzt werden
    fake_api.add("climate", area, climate_entity="climate.other")
    node = add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area)
    await setup_integration(hass)
    assert calls_of(node, "raumwerte") == [{"temperatur": 21.0, "feuchte": 44.0}]
    assert fake_api.sources == {}
    assert "nicht kompatibel (compatible 4, erwartet 3)" in caplog.text
    issue = ir.async_get(hass).async_get_issue("lueftungsknoten", "room_properties_api")
    assert issue is not None and issue.translation_key == "room_properties_incompatible"
    assert build_overview(hass)["room_properties_api"] == "incompatible"

    # Einmal täglich wird erneut gewarnt
    caplog.clear()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(days=1, seconds=1))
    await hass.async_block_till_done()
    assert "nicht kompatibel" in caplog.text


async def test_values_are_saved_and_used_on_error(
    hass: HomeAssistant, fake_api: FakeApi, hass_storage: dict[str, Any]
) -> None:
    """Gelesene Raumdaten werden gespeichert und gelten weiter, wenn die Abfrage scheitert."""
    area = ar.async_get(hass).async_create("Raum A").id
    hass.states.async_set("climate.group_a", "auto", {"current_temperature": 20.6, "current_humidity": 46})
    fake_api.add("climate", area, climate_entity="climate.group_a")
    add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01", area_id=area)
    entry = await setup_integration(hass)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done()
    assert hass_storage[STORE_KEY]["data"]["rooms"][area]["climate_entity"] == "climate.group_a"
    assert ir.async_get(hass).async_get_issue("lueftungsknoten", "room_properties_api") is None

    def broken(*args: Any, **kwargs: Any) -> list[Any]:
        raise RuntimeError("kaputt")

    fake_api.query = broken  # type: ignore[method-assign]
    hub = entry.runtime_data
    hub.room_properties.refresh()
    node = next(iter(hub.nodes.values()))
    assert hub.room_properties.room(node).climate_entity == "climate.group_a"


async def test_check_version_of_room_properties_is_used(hass: HomeAssistant, fake_api: FakeApi) -> None:
    """Hat Raumeigenschaften check_version(), entscheidet es."""
    asked: list[tuple[int, int]] = []

    def check_version(current: int, compatible: int) -> str:
        asked.append((current, compatible))
        return "incompatible"

    fake_api.check_version = check_version  # type: ignore[attr-defined]
    add_node(hass, "x-1-lueftung-aa0001", "AA:00:00:00:00:01")
    await setup_integration(hass)
    assert asked and asked[0] == (4, 3)
    assert build_overview(hass)["room_properties_api"] == "incompatible"
    assert fake_api.sources == {}
