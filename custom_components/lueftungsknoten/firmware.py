"""Firmware der Knoten aktualisieren: einmal im ESPHome Device Builder bauen, dann je Knoten aufspielen.

Alle Knoten teilen sich eine ESPHome-Datei. Ohne Ziel spielt ESPHome sie nur auf den ersten gefundenen Knoten;
diese Klasse nennt dem Device Builder für jeden Knoten das Ziel. Den Zugang dazu hat die ESPHome-Integration.
Aufgespielt wird nur auf Anforderung (Update-Entität oder Taste), nie von selbst.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import hashlib
import logging
from typing import Any

import aiohttp
from homeassistant.core import CALLBACK_TYPE, HassJob, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.util.hass_dict import HassKey

from .const import COORDINATOR_ROLES, DOMAIN
from .node import ESPHOME_DOMAIN, Node, discover_nodes, parse_version

_LOGGER = logging.getLogger(__name__)

PROJECT = "eigenbau.luefterknoten"  # esphome: project: name
SHARED_FILE = "lueftungsknoten.yaml"  # so heißt die gemeinsame Datei im Bundle
INCLUDED_FILE = "lueftung.yaml"  # von ihr eingebunden; für sich gültig, aber ohne die Anpassungen des Nutzers
# Platzhalter aus dem Bundle: Damit fände ein Knoten nach dem Aufspielen kein Netz mehr
PLACEHOLDER_TLV = "0e080000000000000000"

CHECK_INTERVAL = 30 * 60.0  # s; jede Prüfung löst im Device Builder ein "esphome config" aus
RETRY_INTERVAL = 5 * 60.0  # s, solange keine Datei gefunden ist (z. B. Device Builder startet noch)
CHECK_COOLDOWN = 10.0  # s; "Nach Updates suchen" fragt jede Entität einzeln
CONFIG_TIMEOUT = 120.0
BUILD_TIMEOUT = 60 * 60.0  # der erste Bau lädt auch die Werkzeuge
UPLOAD_TIMEOUT = 20 * 60.0  # über Thread mehrere Minuten
RETURN_TIMEOUT = 5 * 60.0  # Neustart und Wiederverbinden
RETURN_POLL = 2.0

STEP_WAITING = "wartet"
STEP_BUILDING = "baut"
STEP_UPLOADING = "spielt auf"
STEP_RESTARTING = "startet neu"

ISSUE_FAILED = "firmware_update_failed"


class FirmwareError(HomeAssistantError):
    """Update nicht möglich oder abgebrochen; ``key`` = Text unter ``exceptions`` in den Übersetzungen."""

    def __init__(self, key: str, **placeholders: str) -> None:
        """Fehler mit übersetztem Text."""
        super().__init__(
            key, translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders
        )
        self.key = key


@dataclass(frozen=True)
class Firmware:
    """Die gemeinsame Firmware, wie sie im Device Builder liegt."""

    configuration: str  # Dateiname
    version: str
    placeholder: bool  # thread_tlv in secrets.yaml ist noch der Platzhalter
    key_hash: str  # Prüfsumme des API-Schlüssels, nur zum Vergleichen


def get_dashboard(hass: HomeAssistant) -> Any | None:
    """Device Builder, wie ihn die ESPHome-Integration kennt; None ohne."""
    try:
        from homeassistant.components.esphome.dashboard import async_get_dashboard  # noqa: PLC0415
    except ImportError:
        return None
    return async_get_dashboard(hass)


def _key_hash(key: Any) -> str:
    return hashlib.sha256(str(key or "").encode()).hexdigest()


def _parse_config(configuration: str, config: dict[str, Any] | None) -> Firmware | None:
    """Projekt und Version aus der aufgelösten Datei. Sie enthält Secrets: nichts davon behalten/loggen."""
    esphome = (config or {}).get("esphome") or {}
    project = esphome.get("project") or {}
    if project.get("name") != PROJECT or not esphome.get("name_add_mac_suffix"):
        return None
    if parse_version(version := str(project.get("version"))) is None:
        return None
    return Firmware(
        configuration,
        version,
        (config.get("openthread") or {}).get("tlv") == PLACEHOLDER_TLV,
        _key_hash(((config.get("api") or {}).get("encryption") or {}).get("key")),
    )


def _key_matches(hass: HomeAssistant, firmware: Firmware, mac: str) -> bool:
    """Home Assistant spricht mit dem Knoten schon mit dem Schlüssel aus der Datei.

    Sonst nähme der Knoten die Firmware nicht an oder wäre danach nicht mehr verbunden. Ob der Schlüssel der
    Platzhalter ist, spielt keine Rolle: Ein Update ändert ihn dann nicht.
    """
    entry = hass.config_entries.async_entry_for_domain_unique_id(ESPHOME_DOMAIN, mac)
    return entry is not None and _key_hash(entry.data.get("noise_psk")) == firmware.key_hash


def _connected_address(hass: HomeAssistant, node: Node) -> str | None:
    """Adresse, unter der Home Assistant gerade mit dem Knoten verbunden ist."""
    entry = hass.config_entries.async_entry_for_domain_unique_id(ESPHOME_DOMAIN, node.mac)
    client = getattr(getattr(entry, "runtime_data", None), "client", None)
    address = getattr(client, "connected_address", None)
    return address if isinstance(address, str) and address else None


def _target(hass: HomeAssistant, node: Node) -> str | None:
    """Ziel zum Aufspielen: verbundene Adresse (Thread-Namen löst nicht jeder auf), sonst Name."""
    if address := _connected_address(hass, node):
        return address
    hostname = node.value(hass, "hostname") or node.esphome_name
    return f"{hostname}.local" if hostname else None


class FirmwareManager:
    """Verfügbare Firmware beobachten und auf Anforderung aufspielen."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Einmal je Home Assistant; unabhängig vom Neuladen der Einträge."""
        self.hass = hass
        self.firmware: Firmware | None = None
        self.steps: dict[str, str] = {}  # MAC -> laufender Schritt
        self._queue: list[str] = []
        self._results: dict[str, asyncio.Future[FirmwareError | None]] = {}
        self._running = False
        self._listeners: list[CALLBACK_TYPE] = []
        self._timer: CALLBACK_TYPE | None = None
        self._check_lock = asyncio.Lock()
        self._last_check: float | None = None

    # ------------------------------------------------------------------ Beobachten

    @callback
    def async_add_listener(self, update: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Über Änderungen informieren; geprüft wird nur, solange jemand zuhört."""
        self._listeners.append(update)
        if len(self._listeners) == 1:
            self._schedule(0)

        @callback
        def remove() -> None:
            self._listeners.remove(update)
            if not self._listeners and self._timer:
                self._timer()
                self._timer = None

        return remove

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    @callback
    def _schedule(self, delay: float) -> None:
        if self._timer:
            self._timer()
        self._timer = async_call_later(self.hass, delay, HassJob(self._async_timer, cancel_on_shutdown=True))

    async def _async_timer(self, _now: datetime) -> None:
        self._timer = None
        await self.async_check()
        if self._listeners:
            self._schedule(CHECK_INTERVAL if self.firmware else RETRY_INTERVAL)

    async def async_check(self) -> None:
        """Version im Device Builder nachsehen. Ist er nicht erreichbar, bleibt der letzte Stand stehen."""
        async with self._check_lock:
            if self._last_check is not None and self.hass.loop.time() - self._last_check < CHECK_COOLDOWN:
                return
            try:
                firmware = await self._async_read()
            except FirmwareError as err:
                _LOGGER.debug("Firmware im Device Builder nicht gelesen: %s", err.key)
                return
            finally:
                self._last_check = self.hass.loop.time()
        self._set_firmware(firmware)

    @callback
    def _set_firmware(self, firmware: Firmware | None) -> None:
        if firmware != self.firmware:
            self.firmware = firmware
            self._notify()

    async def _async_read(self) -> Firmware | None:
        """Gemeinsame Datei im Device Builder suchen und ihre Version lesen; None = keine da."""
        if (dashboard := get_dashboard(self.hass)) is None:
            return None
        names = {SHARED_FILE.removesuffix(".yaml")}
        for node in discover_nodes(self.hass).values():
            hostname = node.value(self.hass, "hostname") or node.esphome_name or ""
            names.add(hostname.removesuffix(f"-{node.mac.replace(':', '')[-6:]}"))
        try:
            async with asyncio.timeout(CONFIG_TIMEOUT):
                devices = (await dashboard.api.get_devices())["configured"]
                files = {
                    device["configuration"]
                    for device in devices
                    if device["configuration"] == SHARED_FILE or device["name"] in names
                }
                for file in sorted(files, key=lambda f: (f != SHARED_FILE, f == INCLUDED_FILE, f)):
                    # Eine fehlerhafte Datei bricht hier ab: Es soll nicht unbemerkt eine andere gelten
                    if firmware := _parse_config(file, await dashboard.api.get_config(file)):
                        return firmware
        except aiohttp.ClientResponseError as err:
            if err.status == 422:
                raise FirmwareError("firmware_config_invalid") from err
            raise FirmwareError("firmware_builder_unreachable") from err
        except (aiohttp.ClientError, TimeoutError, KeyError, ValueError) as err:
            raise FirmwareError("firmware_builder_unreachable") from err
        return None

    # ------------------------------------------------------------------ Aufspielen

    def installable(self, node: Node) -> bool:
        """Knoten nimmt die gemeinsame Firmware an (ab 2.12.0) und der Device Builder hat sie."""
        return self.firmware is not None and node.has_settings(self.hass)

    def pending(self, node: Node) -> bool:
        """Verbundener Knoten mit älterer Firmware als im Device Builder, der nicht schon an der Reihe ist."""
        return (
            self.installable(node)
            and node.mac not in self.steps
            and node.available(self.hass)
            and (node.version(self.hass) or ()) < (parse_version(self.firmware.version) or ())  # type: ignore[union-attr]
        )

    async def async_install(self, macs: list[str]) -> None:
        """Knoten einreihen und warten, bis sie fertig sind.

        Gebaut wird einmal je Durchlauf. Knoten, die währenddessen dazukommen, sind im selben
        Durchlauf an der Reihe. Nach einem Fehler bleiben alle weiteren Knoten unberührt.
        """
        if any(mac in self.steps for mac in macs):
            raise FirmwareError("firmware_already_running")
        results = []
        for mac in macs:
            self.steps[mac] = STEP_WAITING
            self._queue.append(mac)
            self._results[mac] = self.hass.loop.create_future()
            results.append(self._results[mac])
        self._notify()
        if macs and not self._running:
            self._running = True
            self.hass.async_create_background_task(self._async_run(), "lueftungsknoten_firmware")
        # Bricht der Aufrufer ab, läuft der Durchlauf weiter
        errors = [error for result in results if (error := await asyncio.shield(result))]
        if errors:
            raise next((e for e in errors if e.key != "firmware_not_started"), errors[0])

    async def _async_run(self) -> None:
        current: str | None = None
        error: FirmwareError | None = None
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_FAILED)
        try:
            dashboard, firmware = await self._async_build()
            while self._queue:
                # Koordinator zuletzt, damit der Bus bis dahin seinen Takt behält
                nodes = discover_nodes(self.hass)
                current = min(self._queue, key=lambda mac: self._is_coordinator(nodes.get(mac)))
                self._queue.remove(current)
                await self._async_flash(dashboard, firmware, current)
                self._finish(current, None)
                current = None
        except FirmwareError as err:
            error = err
        except Exception:
            _LOGGER.exception("Firmware-Update unerwartet abgebrochen")
            error = FirmwareError("firmware_unexpected")
        finally:
            # Auch beim Beenden von Home Assistant niemanden warten lassen
            self._running = False
            if error is not None:
                self._report(error, current)
            skipped = FirmwareError("firmware_not_started")
            if current is not None:
                self._finish(current, error or skipped)
            for mac in self._queue:
                # Ohne ``current`` ist schon das Bauen gescheitert: Das ist der Grund für alle
                self._finish(mac, error if error is not None and current is None else skipped)
            self._queue.clear()

    def _is_coordinator(self, node: Node | None) -> bool:
        return node is not None and node.role(self.hass) in COORDINATOR_ROLES

    @callback
    def _finish(self, mac: str, error: FirmwareError | None) -> None:
        self.steps.pop(mac, None)
        result = self._results.pop(mac)
        if not result.done():
            result.set_result(error)
        self._notify()

    @callback
    def _report(self, error: FirmwareError, mac: str | None) -> None:
        """Fehler auch dann zeigen, wenn die Seite inzwischen zu ist."""
        node = discover_nodes(self.hass).get(mac) if mac else None
        name = node.name if node else "–"
        _LOGGER.warning("Firmware-Update abgebrochen (%s): %s", name, error.key)
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            ISSUE_FAILED,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_FAILED if node else "firmware_build_failed",
            translation_placeholders={"node": name},
        )

    @callback
    def _step(self, macs: list[str], step: str) -> None:
        self.steps.update(dict.fromkeys(macs, step))
        self._notify()

    async def _async_build(self) -> tuple[Any, Firmware]:
        """Datei frisch lesen, prüfen und bauen."""
        dashboard = get_dashboard(self.hass)
        firmware = await self._async_read()
        self._set_firmware(firmware)
        if dashboard is None or firmware is None:
            raise FirmwareError("firmware_no_file")
        if firmware.placeholder:
            raise FirmwareError("firmware_placeholder")
        for mac in self._queue:
            self._check_key(firmware, mac)  # vor dem Bauen, das dauert lange
        self._step(self._queue, STEP_BUILDING)
        _LOGGER.info("Firmware %s wird gebaut", firmware.version)
        if not await self._async_job(dashboard.api.compile, BUILD_TIMEOUT, firmware.configuration):
            raise FirmwareError("firmware_build_error")
        self._step(self._queue, STEP_WAITING)
        return dashboard, firmware

    def _check_key(self, firmware: Firmware, mac: str) -> None:
        if not _key_matches(self.hass, firmware, mac):
            node = discover_nodes(self.hass).get(mac)
            raise FirmwareError("firmware_key_differs", node=node.name if node else mac[-8:])

    async def _async_job(self, job: Callable[..., Any], limit: float, *args: str) -> bool:
        """Auftrag im Device Builder; False bei Fehler, Abbruch dort oder Zeitüberschreitung."""
        try:
            async with asyncio.timeout(limit):
                return bool(await job(*args))
        except TimeoutError:
            return False
        except (aiohttp.ClientError, ValueError) as err:
            raise FirmwareError("firmware_builder_unreachable") from err

    async def _async_flash(self, dashboard: Any, firmware: Firmware, mac: str) -> None:
        """Auf einen Knoten aufspielen und warten, bis er sich mit der neuen Version meldet."""
        wanted = parse_version(firmware.version) or ()
        node = discover_nodes(self.hass).get(mac)
        if node is None or not node.available(self.hass) or (target := _target(self.hass, node)) is None:
            raise FirmwareError("firmware_node_offline", node=node.name if node else mac[-8:])
        if not node.has_settings(self.hass):
            raise FirmwareError("firmware_node_too_old", node=node.name)
        if (node.version(self.hass) or ()) >= wanted:
            return
        self._check_key(firmware, mac)  # auch für Knoten, die erst nach dem Bauen dazukamen
        self._step([mac], STEP_UPLOADING)
        _LOGGER.info("Firmware %s wird auf %s aufgespielt", firmware.version, node.name)
        if not await self._async_job(dashboard.api.upload, UPLOAD_TIMEOUT, firmware.configuration, target):
            raise FirmwareError("firmware_upload_error", node=node.name)
        self._step([mac], STEP_RESTARTING)
        try:
            async with asyncio.timeout(RETURN_TIMEOUT):
                while not (
                    (node := discover_nodes(self.hass).get(mac, node)).available(self.hass)
                    and node.version(self.hass) == wanted
                ):
                    await asyncio.sleep(RETURN_POLL)
        except TimeoutError as err:
            raise FirmwareError("firmware_node_not_back", node=node.name) from err
        _LOGGER.info("%s läuft mit Firmware %s", node.name, firmware.version)


DATA_FIRMWARE: HassKey[FirmwareManager] = HassKey(f"{DOMAIN}_firmware")
