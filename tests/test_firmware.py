"""Firmware-Update über den ESPHome Device Builder (nachgebildet)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
import pytest

from custom_components.lueftungsknoten import firmware as fw
from custom_components.lueftungsknoten.const import DOMAIN

from .conftest import FakeNode, add_node, setup_integration

MAC_A = "aa:bb:cc:00:00:01"
MAC_B = "aa:bb:cc:00:00:02"
MAC_C = "aa:bb:cc:00:00:03"


def _config(
    version: str = "2.12.1", key: str = "geheim", tlv: str = "0e08ff", **esphome: Any
) -> dict[str, Any]:
    return {
        "esphome": {
            "name": "lueftung",
            "name_add_mac_suffix": True,
            "project": {"name": "eigenbau.luefterknoten", "version": version},
            **esphome,
        },
        "api": {"encryption": {"key": key}},
        "openthread": {"tlv": tlv},
    }


class FakeBuilder:
    """Device Builder: zeichnet Aufträge auf; ein Upload bringt den Knoten auf die neue Version."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.api = self
        self.files: dict[str, dict[str, Any] | Exception | None] = {"lueftungsknoten.yaml": _config()}
        self.nodes: dict[str, FakeNode] = {}
        self.jobs: list[tuple[str, ...]] = []
        self.build_ok = True
        self.fail: set[str] = set()  # Ziele
        self.silent: set[str] = set()  # Ziele, die danach nicht zurückkommen
        self.gate: asyncio.Event | None = None

    async def get_devices(self) -> dict[str, Any]:
        return {"configured": [{"name": "lueftung", "configuration": f} for f in self.files]}

    async def get_config(self, configuration: str) -> dict[str, Any] | None:
        config = self.files[configuration]
        if isinstance(config, Exception):
            raise config
        return config

    async def compile(self, configuration: str) -> bool:
        self.jobs.append(("compile", configuration))
        if self.gate:
            await self.gate.wait()
        return self.build_ok

    async def upload(self, configuration: str, port: str) -> bool:
        self.jobs.append(("upload", configuration, port))
        if port in self.fail:
            return False
        node = self.nodes[port]
        state = "unavailable" if port in self.silent else "2.12.1 · Twin"
        self.hass.states.async_set(node.eid("Konfiguration"), state)
        return True


@pytest.fixture
def builder(hass: HomeAssistant) -> Iterator[FakeBuilder]:
    """Device Builder, den die ESPHome-Integration kennt."""
    fake = FakeBuilder(hass)
    with (
        patch.object(fw, "get_dashboard", return_value=fake),
        patch.object(fw, "CHECK_COOLDOWN", 0),
        patch.object(fw, "RETURN_POLL", 0),
        patch.object(fw, "RETURN_TIMEOUT", 0.05),
    ):
        yield fake


async def _setup(
    hass: HomeAssistant, builder: FakeBuilder, *nodes: tuple[str, str, str]
) -> tuple[str, dict[str, str]]:
    """Knoten (MAC, Rolle, Version) einrichten; Rückgabe: Taste und Update-Entität je MAC."""
    for mac, role, version in nodes:
        name = f"lueftung-{mac.replace(':', '')[-6:]}"
        builder.nodes[f"{name}.local"] = add_node(hass, name, mac, role=role, version=version)
        esphome = hass.config_entries.async_entry_for_domain_unique_id("esphome", mac)
        hass.config_entries.async_update_entry(esphome, data={**esphome.data, "noise_psk": "geheim"})
    entry = await setup_integration(hass)
    await hass.data[fw.DATA_FIRMWARE].async_check()
    await hass.async_block_till_done()
    ent_reg = er.async_get(hass)
    button = ent_reg.async_get_entity_id("button", DOMAIN, f"{entry.entry_id}_house_update_all")
    updates = {mac: ent_reg.async_get_entity_id("update", DOMAIN, f"{mac}_firmware") for mac, _, _ in nodes}
    return button, updates


async def _install(hass: HomeAssistant, entity_id: str) -> None:
    await hass.services.async_call("update", "install", {"entity_id": entity_id}, blocking=True)


async def _press(hass: HomeAssistant, button: str) -> None:
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)


async def test_install_one_node(hass: HomeAssistant, builder: FakeBuilder) -> None:
    """Anzeige mit beiden Versionen; ohne Auftrag wird nichts gebaut; danach aktuell."""
    button, updates = await _setup(
        hass, builder, (MAC_A, "Koordinator", "2.12.0"), (MAC_B, "Teilnehmer", "2.12.0")
    )
    state = hass.states.get(updates[MAC_A])
    assert state.state == "on"
    assert (state.attributes["installed_version"], state.attributes["latest_version"]) == ("2.12.0", "2.12.1")
    assert state.attributes["auto_update"] is False
    assert builder.jobs == []

    await _install(hass, updates[MAC_A])
    assert builder.jobs == [
        ("compile", "lueftungsknoten.yaml"),
        ("upload", "lueftungsknoten.yaml", "lueftung-000001.local"),
    ]
    await hass.async_block_till_done()
    state = hass.states.get(updates[MAC_A])
    assert (state.state, state.attributes["in_progress"]) == ("off", False)
    assert hass.states.get(updates[MAC_B]).state == "on"
    assert hass.states.get(button).state != "unavailable"


async def test_update_all_builds_once(hass: HomeAssistant, builder: FakeBuilder) -> None:
    """Einmal bauen, Koordinator zuletzt; aktuelle Knoten bleiben unberührt."""
    button, updates = await _setup(
        hass,
        builder,
        (MAC_A, "Koordinator", "2.12.0"),
        (MAC_B, "Teilnehmer", "2.12.0"),
        (MAC_C, "Teilnehmer", "2.12.1"),
    )
    builder.gate = asyncio.Event()
    task = hass.async_create_task(_press(hass, button))
    await asyncio.sleep(0.01)
    state = hass.states.get(updates[MAC_A])
    assert (state.attributes["in_progress"], state.attributes["schritt"]) == (True, "baut")
    with pytest.raises(HomeAssistantError):
        await _install(hass, updates[MAC_A])  # läuft schon
    builder.gate.set()
    await task
    assert builder.jobs == [
        ("compile", "lueftungsknoten.yaml"),
        ("upload", "lueftungsknoten.yaml", "lueftung-000002.local"),
        ("upload", "lueftungsknoten.yaml", "lueftung-000001.local"),
    ]
    await hass.async_block_till_done()
    assert hass.states.get(button).state == "unavailable"


async def test_updates_page_shares_one_run(hass: HomeAssistant, builder: FakeBuilder) -> None:
    """Zwei Knoten einzeln gestartet: ein Bau, nie zwei Uploads zugleich."""
    _, updates = await _setup(
        hass, builder, (MAC_A, "Koordinator", "2.12.0"), (MAC_B, "Teilnehmer", "2.12.0")
    )
    builder.gate = asyncio.Event()
    tasks = [hass.async_create_task(_install(hass, entity_id)) for entity_id in updates.values()]
    await asyncio.sleep(0.01)
    builder.gate.set()
    await asyncio.gather(*tasks)
    assert [job[0] for job in builder.jobs] == ["compile", "upload", "upload"]


@pytest.mark.parametrize("kind", ["fail", "silent"])
async def test_stops_after_failure(hass: HomeAssistant, builder: FakeBuilder, kind: str) -> None:
    """Upload scheitert oder der Knoten kommt nicht zurück: Rest unberührt, Hinweis bis zum nächsten."""
    button, updates = await _setup(
        hass, builder, (MAC_A, "Koordinator", "2.12.0"), (MAC_B, "Teilnehmer", "2.12.0")
    )
    getattr(builder, kind).add("lueftung-000002.local")
    with pytest.raises(HomeAssistantError) as err:
        await _press(hass, button)
    key = {"fail": "firmware_upload_error", "silent": "firmware_node_not_back"}[kind]
    assert err.value.translation_key == key
    assert [job[0] for job in builder.jobs] == ["compile", "upload"]
    assert hass.states.get(updates[MAC_A]).attributes["in_progress"] is False
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, fw.ISSUE_FAILED).translation_key == fw.ISSUE_FAILED

    await _install(hass, updates[MAC_A])  # neuer Anlauf
    assert issues.async_get_issue(DOMAIN, fw.ISSUE_FAILED) is None


@pytest.mark.parametrize(
    ("change", "key"),
    [
        ({"build_ok": False}, "firmware_build_error"),
        ({"files": {"lueftungsknoten.yaml": _config(tlv=fw.PLACEHOLDER_TLV)}}, "firmware_placeholder"),
        ({"files": {"lueftungsknoten.yaml": _config(key="anders")}}, "firmware_key_differs"),
        ({"files": {}}, "firmware_no_file"),
        (
            {"files": {"lueftungsknoten.yaml": aiohttp.ClientConnectionError(), "lueftung.yaml": _config()}},
            "firmware_builder_unreachable",
        ),
        (
            {
                "files": {
                    "lueftungsknoten.yaml": aiohttp.ClientResponseError(None, (), status=422),
                    "lueftung.yaml": _config(),
                }
            },
            "firmware_config_invalid",
        ),
    ],
)
async def test_nothing_uploaded(
    hass: HomeAssistant, builder: FakeBuilder, change: dict[str, Any], key: str
) -> None:
    """Bau scheitert, Schlüssel oder Datei passen nicht: kein Knoten wird angefasst."""
    _, updates = await _setup(hass, builder, (MAC_A, "Koordinator", "2.12.0"))
    for name, value in change.items():
        setattr(builder, name, value)
    with pytest.raises(HomeAssistantError) as err:
        await _install(hass, updates[MAC_A])
    assert err.value.translation_key == key
    assert not [job for job in builder.jobs if job[0] == "upload"]
    issue = ir.async_get(hass).async_get_issue(DOMAIN, fw.ISSUE_FAILED)
    assert issue.translation_key == "firmware_build_failed"


async def test_old_or_offline_nodes(hass: HomeAssistant, builder: FakeBuilder) -> None:
    """Unter 2.12.0 nur anzeigen; ein getrennter Knoten hält "Alle" nicht auf."""
    button, updates = await _setup(
        hass,
        builder,
        (MAC_A, "Koordinator", "2.11.0"),
        (MAC_B, "Teilnehmer", "2.12.0"),
        (MAC_C, "Teilnehmer", "2.12.0"),
    )
    assert hass.states.get(updates[MAC_A]).state == "on"
    with pytest.raises(HomeAssistantError):
        await _install(hass, updates[MAC_A])
    offline = builder.nodes["lueftung-000003.local"]
    for entity_id in offline.entity_ids.values():
        hass.states.async_set(entity_id, "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(updates[MAC_C]).state == "unavailable"
    await _press(hass, button)
    assert [job[-1] for job in builder.jobs] == ["lueftungsknoten.yaml", "lueftung-000002.local"]


async def test_target_is_connected_address(hass: HomeAssistant, builder: FakeBuilder) -> None:
    """Ist HA verbunden, geht das Aufspielen an genau diese Adresse."""
    _, updates = await _setup(hass, builder, (MAC_A, "Koordinator", "2.12.0"))
    builder.nodes["fd00::1"] = builder.nodes["lueftung-000001.local"]
    esphome = hass.config_entries.async_entries("esphome")[0]
    esphome.runtime_data = SimpleNamespace(client=SimpleNamespace(connected_address="fd00::1"))
    await _install(hass, updates[MAC_A])
    assert builder.jobs[-1] == ("upload", "lueftungsknoten.yaml", "fd00::1")


async def test_file_choice(hass: HomeAssistant, builder: FakeBuilder) -> None:
    """Fremde Projekte und Dateien für einen einzelnen Knoten zählen nicht; der Stand übersteht Ausfälle."""
    builder.files = {
        "lueftung.yaml": _config("2.12.9"),
        "fremd.yaml": _config("9.0.0", project={"name": "andere.sache", "version": "9.0.0"}),
        "einzeln.yaml": _config("9.0.0", name_add_mac_suffix=False),
        "haus.yaml": _config("2.13.0"),
    }
    await _setup(hass, builder, (MAC_A, "Koordinator", "2.12.0"))
    manager = hass.data[fw.DATA_FIRMWARE]
    assert manager.firmware == fw.Firmware("haus.yaml", "2.13.0", False, fw._key_hash("geheim"))

    builder.files["haus.yaml"] = aiohttp.ClientConnectionError()
    await manager.async_check()
    assert manager.firmware.version == "2.13.0"


async def test_placeholder_key_in_use(hass: HomeAssistant, builder: FakeBuilder) -> None:
    """Läuft der Knoten schon mit dem Platzhalter als API-Schlüssel, hindert der das Update nicht."""
    key = "UExBVFpIQUxURVItQklUVEUtRVJTRVRaRU4tMDAwMCE="
    builder.files = {"lueftungsknoten.yaml": _config(key=key)}
    _, updates = await _setup(hass, builder, (MAC_A, "Koordinator", "2.12.0"))
    esphome = hass.config_entries.async_entries("esphome")[0]
    hass.config_entries.async_update_entry(esphome, data={**esphome.data, "noise_psk": key})
    await _install(hass, updates[MAC_A])
    assert [job[0] for job in builder.jobs] == ["compile", "upload"]


async def test_without_builder(hass: HomeAssistant) -> None:
    """Ohne Device Builder: keine neue Version, keine Taste, sonst läuft alles."""
    add_node(hass, "lueftung-000001", MAC_A, version="2.12.0")
    entry = await setup_integration(hass)
    await hass.async_block_till_done()
    ent_reg = er.async_get(hass)
    update = hass.states.get(ent_reg.async_get_entity_id("update", DOMAIN, f"{MAC_A}_firmware"))
    assert update.state == "unknown"
    button = ent_reg.async_get_entity_id("button", DOMAIN, f"{entry.entry_id}_house_update_all")
    assert hass.states.get(button).state == "unavailable"
