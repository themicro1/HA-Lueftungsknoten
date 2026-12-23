"""Diagnose auf Abruf: Livewerte, Puffer blockweise lesen, nur für Administratoren."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta
import json
import struct
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest

from custom_components.lueftungsknoten.diagnostics import async_get_config_entry_diagnostics
from custom_components.lueftungsknoten.reader import ReadError

from .conftest import FakeNode, add_node, setup_integration

MAC_A = "aa:bb:cc:00:00:01"
LIVE = {
    "luefter_1_innen": 20.5,
    "luefter_1_aussen": 3.2,
    "richtung_1": "Zuluft",
    "wrg_1": None,
    "letzte_phase": 62.4,
    "neues_feld": 1,
}
HISTORY = struct.Struct("<4h4B")
PHASE = struct.Struct("<IH4h2B")
RADIO = struct.Struct("<b5B")


class FakeBuffer:
    """Aktion ``diagnose`` eines Knotens."""

    def __init__(self, hass: HomeAssistant, node: FakeNode, block: int = 2) -> None:
        """Dienst registrieren."""
        self.block = block
        self.calls: list[dict[str, Any]] = []
        self.error: Exception | None = None
        self.override: dict[str, Any] = {}
        self.now = 1000
        self.first = 5  # ältere Sätze sind schon überschrieben
        self.records: dict[str, list[bytes]] = {
            "verlauf": [
                HISTORY.pack(2050 + i, -320, -32768, -32768, 255, 40, 1 | 2 << 2, 98) for i in range(5)
            ],
            "phasen": [
                PHASE.pack(900, 624, 812, 1850, 320, 2150, 1, 1),
                PHASE.pack(990, 0, -32768, -32768, -32768, -32768, 1, 2),
            ],
            "funk": [RADIO.pack(-75, 3, 2, 4, 255, 0), RADIO.pack(0, 255, 255, 0, 0, 0)],
        }
        hass.services.async_register(
            "esphome",
            f"{node.name.replace('-', '_')}_diagnose",
            self._handle,
            supports_response=SupportsResponse.ONLY,
        )

    async def _handle(self, call: ServiceCall) -> dict[str, Any]:
        self.calls.append(dict(call.data))
        if self.error:
            raise self.error
        part = call.data["teil"]
        head = {"format": 1, "teil": part, "jetzt": self.now}
        if part == "live":
            return {**head, **LIVE, **self.override}
        records = self.records[part]
        start = max(call.data["ab"], self.first)
        rows = records[start - self.first : start - self.first + self.block]
        return {
            **head,
            "ab": start,
            "naechster": start + len(rows),
            "ende": self.first + len(records),
            "satz": len(records[0]),
            **({} if part == "phasen" else {"takt": 30 if part == "verlauf" else 300, "alter": 10}),
            "daten": base64.b64encode(b"".join(rows)).decode(),
            **self.override,
        }


async def test_live_admin_only(hass: HomeAssistant, hass_ws_client, hass_read_only_access_token) -> None:
    """Livewerte mit den Schlüsseln der Karte; ohne Adminrechte abgelehnt."""
    assert await async_setup_component(hass, "websocket_api", {})
    buffer = FakeBuffer(hass, add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.11.0"))
    await setup_integration(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "lueftungsknoten/overview"})
    overview = (await client.receive_json())["result"]
    assert overview["zones"][0]["nodes"][0]["live"] is True
    assert not buffer.calls  # die Übersicht allein liest nichts

    await client.send_json_auto_id({"type": "lueftungsknoten/live", "mac": MAC_A})
    msg = await client.receive_json()
    assert msg["result"] == {
        "inside_1": 20.5,
        "outside_1": 3.2,
        "direction_1": "Zuluft",
        "hrv_1": None,
        "last_phase": 62.4,
    }
    # gleich noch einmal: aus dem Zwischenspeicher
    await client.send_json_auto_id({"type": "lueftungsknoten/live", "mac": MAC_A})
    assert (await client.receive_json())["success"]
    assert len(buffer.calls) == 1

    await client.send_json_auto_id({"type": "lueftungsknoten/live", "mac": "aa:bb:cc:00:00:99"})
    assert (await client.receive_json())["error"]["code"] == "not_found"

    user = await hass_ws_client(hass, hass_read_only_access_token)
    await user.send_json_auto_id({"type": "lueftungsknoten/live", "mac": MAC_A})
    assert (await user.receive_json())["error"]["code"] == "unauthorized"
    assert len(buffer.calls) == 1


async def test_old_firmware(hass: HomeAssistant, hass_ws_client) -> None:
    """Firmware ohne die Aktion: kein Abruf, Karte erfährt es über ``live``."""
    assert await async_setup_component(hass, "websocket_api", {})
    add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.10.2")
    entry = await setup_integration(hass)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "lueftungsknoten/overview"})
    assert (await client.receive_json())["result"]["zones"][0]["nodes"][0]["live"] is False
    await client.send_json_auto_id({"type": "lueftungsknoten/live", "mac": MAC_A})
    assert (await client.receive_json())["error"]["code"] == "read_failed"
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["knoten"][0]["diagnosepuffer"] is None


async def test_parts_in_blocks(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Puffer blockweise lesen, Werte umrechnen, Zeiten aus Takt bzw. Knotenuhr."""
    buffer = FakeBuffer(hass, add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.11.0"))
    entry = await setup_integration(hass)
    freezer.move_to("2026-01-10T12:00:00+00:00")
    result = await async_get_config_entry_diagnostics(hass, entry)
    json.dumps(result)
    data = result["knoten"][0]["diagnosepuffer"]
    assert "fehler" not in data
    assert [c["ab"] for c in buffer.calls if c["teil"] == "verlauf"] == [0, 7, 9]

    now = dt_util.utcnow()
    rows = data["verlauf"]["werte"]
    assert len(rows) == 5
    assert [datetime.fromisoformat(r[0]) for r in rows] == [
        now - timedelta(seconds=10 + 30 * i) for i in reversed(range(5))
    ]
    first = dict(zip(data["verlauf"]["spalten"], rows[0], strict=True))
    del first["zeit"]
    assert first == {
        "luefter_1_innen": 20.5,
        "luefter_1_aussen": -3.2,
        "luefter_2_innen": None,
        "luefter_2_aussen": None,
        "wechselbedarf": None,
        "staerke": 40,
        "richtung_1": "Zuluft",
        "richtung_2": "Abluft",
        "luftstrom": 98,
    }
    phases = data["phasen"]["werte"]
    assert phases[0] == [
        (now - timedelta(seconds=100)).isoformat(), 62.4, 1, "Zuluft", 81.2, 18.5, 3.2, 21.5
    ]  # fmt: skip
    assert phases[1][1:] == [None, 1, "Abluft", None, None, None, None]
    radio = data["funk"]["werte"]
    assert radio[0][1:] == [-75, 3, 2, 4, None]
    assert radio[1][1:] == [None, None, None, 0, 0]


async def test_longer_records_of_newer_firmware(hass: HomeAssistant) -> None:
    """Hinten ergänzte Felder werden übergangen."""
    node = add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.11.0")
    buffer = FakeBuffer(hass, node)
    buffer.records["phasen"] = [r + b"\x07\x07" for r in buffer.records["phasen"]]
    hub = (await setup_integration(hass)).runtime_data
    part = await hub.reader.async_part(hub.nodes[MAC_A], "phasen")
    assert [r[1] for r in part["werte"]] == [62.4, None]


@pytest.mark.parametrize(
    "override",
    [{"daten": "AAAA"}, {"daten": "%%%"}, {"satz": 4}, {"naechster": None}, {"fehler": "unbekannter teil"}],
)
async def test_bad_answers(hass: HomeAssistant, override: dict[str, Any]) -> None:
    """Unverständliche Antworten brechen den Download nicht ab."""
    buffer = FakeBuffer(hass, add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.11.0"))
    entry = await setup_integration(hass)
    hub = entry.runtime_data
    buffer.override = override
    with pytest.raises(ReadError):
        await hub.reader.async_part(hub.nodes[MAC_A], "verlauf")
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert "fehler" in result["knoten"][0]["diagnosepuffer"]


async def test_node_does_not_answer(hass: HomeAssistant) -> None:
    """Fehler beim Aufruf: gemeldet, nicht zwischengespeichert."""
    buffer = FakeBuffer(hass, add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.11.0"))
    hub = (await setup_integration(hass)).runtime_data
    buffer.error = HomeAssistantError("weg")
    with pytest.raises(ReadError):
        await hub.reader.async_live(hub.nodes[MAC_A])
    buffer.error = None
    assert (await hub.reader.async_live(hub.nodes[MAC_A]))["inside_1"] == 20.5


async def _history(client: Any, part: str = "verlauf", **data: Any) -> dict[str, Any]:
    await client.send_json_auto_id({"type": "lueftungsknoten/history", "mac": MAC_A, "part": part, **data})
    return await client.receive_json()


async def test_history_reads_only_new_records(
    hass: HomeAssistant, hass_ws_client, hass_read_only_access_token, freezer: FrozenDateTimeFactory
) -> None:
    """Karte: beim ersten Mal alles, danach nur Neues, nach einem Neustart des Knotens wieder alles."""
    assert await async_setup_component(hass, "websocket_api", {})
    buffer = FakeBuffer(hass, add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.11.0"))
    await setup_integration(hass)
    client = await hass_ws_client(hass)

    user = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await _history(user))["error"]["code"] == "unauthorized"
    assert not buffer.calls

    first = (await _history(client))["result"]
    assert first["vollstaendig"] is True
    assert first["spalten"][0] == "zeit"
    assert len(first["werte"]) == 5
    calls = len(buffer.calls)
    seen = {"stand": first["stand"], "after": first["werte"][-1][0]}

    # kurz darauf: aus dem Zwischenspeicher
    again = (await _history(client, **seen))["result"]
    assert again == {**first, "vollstaendig": False, "werte": []}
    assert len(buffer.calls) == calls

    def later() -> None:
        freezer.tick(30)

    later()
    buffer.now += 30
    buffer.records["verlauf"].append(HISTORY.pack(2100, -320, -32768, -32768, 255, 40, 1, 98))
    new = (await _history(client, **seen))["result"]
    assert [c["ab"] for c in buffer.calls[calls:]] == [10]
    assert [row[1] for row in new["werte"]] == [21.0]
    # eine zweite Karte ohne Stand bekommt alles, ohne dass der Knoten alles neu schickt
    assert len((await _history(client))["result"]["werte"]) == 6
    assert len(buffer.calls) == calls + 1

    # Neustart: Zählung beginnt von vorn
    later()
    buffer.now, buffer.first = 60, 0
    buffer.records["verlauf"] = buffer.records["verlauf"][:2]
    fresh = (await _history(client, **seen))["result"]
    assert fresh["vollstaendig"] is True
    assert fresh["stand"] != first["stand"]
    assert len(fresh["werte"]) == 2

    # Neustart, aber schon mehr Sätze als zuletzt gelesen
    later()
    buffer.now = 90
    buffer.records["verlauf"] = [HISTORY.pack(1900, 0, 0, 0, 0, 0, 0, 0)] * 4
    freezer.tick(3600)
    assert len((await _history(client))["result"]["werte"]) == 4


async def test_history_errors(hass: HomeAssistant, hass_ws_client) -> None:
    """Unbekannter Teil oder Knoten, Knoten antwortet nicht."""
    assert await async_setup_component(hass, "websocket_api", {})
    buffer = FakeBuffer(hass, add_node(hass, "x-1-lueftung-000001", MAC_A, version="2.11.0"))
    await setup_integration(hass)
    client = await hass_ws_client(hass)
    assert (await _history(client, "unsinn"))["error"]["code"] == "invalid_format"
    assert (await _history(client, mac="aa:bb:cc:00:00:99"))["error"]["code"] == "not_found"
    buffer.error = HomeAssistantError("weg")
    assert (await _history(client))["error"]["code"] == "read_failed"
    buffer.error = None
    assert len((await _history(client, "phasen"))["result"]["werte"]) == 2
