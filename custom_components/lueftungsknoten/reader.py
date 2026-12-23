"""Diagnosewerte bei Bedarf vom Knoten lesen (Aktion ``diagnose``, Firmware ab 2.11.0).

Der Knoten hält Livewerte und die letzten 24 h im Arbeitsspeicher und meldet sie nicht als Entitäten.
Satzformate: ``Lueftungsknoten/docs/home-assistant.md``, "Diagnose auf Abruf".
"""

from __future__ import annotations

import asyncio
import base64
import binascii
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import struct
from typing import Any
from uuid import uuid4

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import ACTION_DIAGNOSE
from .node import ESPHOME_DOMAIN, Node

READ_TIMEOUT = 10.0  # s je Aufruf
LIVE_CACHE = 3.0  # s: mehrere offene Karten lösen nur einen Abruf aus
PART_CACHE = 20.0  # s: ebenso für Verlauf, Phasen und Funk
KEEP = timedelta(hours=24)  # so weit reicht auch der Puffer des Knotens
BOOT_TOLERANCE = 60.0  # s: weicht der errechnete Start des Knotens stärker ab, hat er neu gestartet
MAX_BLOCKS = 40  # mehr Antworten braucht kein Teil (Verlauf: 12)

# Feld der Antwort "live" -> Schlüssel der Karte (wie in node.NODE_ENTITIES)
LIVE_KEYS: dict[str, str] = {
    "luefter_1_innen": "inside_1",
    "luefter_1_aussen": "outside_1",
    "luefter_2_innen": "inside_2",
    "luefter_2_aussen": "outside_2",
    "richtung_1": "direction_1",
    "richtung_2": "direction_2",
    "wrg_1": "hrv_1",
    "wrg_2": "hrv_2",
    "phase_seit": "phase_duration",
    "letzte_phase": "last_phase",
    "letzter_zyklus": "last_cycle",
    "wechselbedarf": "switch_need",
    "richtungswechsel": "switch_stage",
    "luftstrom": "airflow",
    "thread_nachbarn": "thread_neighbors",
    "thread_wiederholungen": "thread_retries",
    "thread_kanal_belegt": "thread_channel_busy",
}

_EMPTY_I16 = -32768
_EMPTY_U8 = 255
_DIRECTIONS = {0: "Aus", 1: "Zuluft", 2: "Abluft"}


class ReadError(HomeAssistantError):
    """Knoten antwortet nicht oder unverständlich."""


def _scaled(value: int, factor: float, digits: int) -> float | None:
    return None if value == _EMPTY_I16 else round(value * factor, digits)


def _u8(value: int) -> int | None:
    return None if value == _EMPTY_U8 else value


def _decode_history(raw: tuple[int, ...]) -> list[Any]:
    *temperatures, need, strength, direction, airflow = raw
    return [
        *(_scaled(t, 0.01, 2) for t in temperatures),
        _u8(need),
        _u8(strength),
        _DIRECTIONS.get(direction & 3),
        _DIRECTIONS.get(direction >> 2 & 3),
        _u8(airflow),
    ]


def _decode_phase(raw: tuple[int, ...]) -> list[Any]:
    _end, duration, hrv, supply, outdoor, room, fan, direction = raw
    return [
        round(duration * 0.1, 1) if duration else None,
        fan,
        _DIRECTIONS.get(direction),
        _scaled(hrv, 0.1, 1),
        *(_scaled(t, 0.01, 2) for t in (supply, outdoor, room)),
    ]


def _decode_radio(raw: tuple[int, ...]) -> list[Any]:
    rssi, *rest = raw
    return [rssi or None, *(_u8(v) for v in rest)]


# Teil -> (Satzformat, Spalten, Umrechnung). Längere Sätze neuerer Firmware werden hinten abgeschnitten.
PARTS: dict[str, tuple[struct.Struct, list[str], Callable[[tuple[int, ...]], list[Any]]]] = {
    "verlauf": (
        struct.Struct("<4h4B"),
        [
            "zeit",
            "luefter_1_innen",
            "luefter_1_aussen",
            "luefter_2_innen",
            "luefter_2_aussen",
            "wechselbedarf",
            "staerke",
            "richtung_1",
            "richtung_2",
            "luftstrom",
        ],
        _decode_history,
    ),
    "phasen": (
        struct.Struct("<IH4h2B"),
        ["zeit", "dauer", "luefter", "richtung", "wrg", "zuluft", "aussenluft", "raum"],
        _decode_phase,
    ),
    "funk": (
        struct.Struct("<b4B"),
        ["zeit", "signal", "linkqualitaet", "nachbarn", "wiederholungen", "kanal_belegt"],
        _decode_radio,
    ),
}


@dataclass
class _Read:
    """Ergebnis eines Lesevorgangs."""

    rows: list[list[Any]]
    following: int  # Nummer des nächsten Satzes
    booted: float  # Start des Knotens (Unixzeit)


@dataclass
class _Buffer:
    """Schon gelesene Sätze eines Teils (nur für Knoten, deren Diagnosekarte jemand ansieht)."""

    stand: str
    rows: list[list[Any]]
    following: int = 0
    booted: float = 0.0
    read_at: float = 0.0


class DiagnoseReader:
    """Liest den Diagnosepuffer der Knoten."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Leser für alle Knoten."""
        self.hass = hass
        self._locks: dict[str, asyncio.Lock] = {}
        self._live: dict[str, tuple[float, dict[str, Any]]] = {}
        self._part_locks: dict[tuple[str, str], asyncio.Lock] = {}
        self._buffers: dict[tuple[str, str], _Buffer] = {}

    async def _async_call(self, node: Node, part: str, start: int = 0) -> dict[str, Any]:
        if not node.supports(self.hass, ACTION_DIAGNOSE):
            raise ReadError(f"{node.name}: Firmware ohne Diagnose auf Abruf (ab 2.11.0) oder nicht verbunden")
        service = node.service_name(self.hass, ACTION_DIAGNOSE)
        assert service is not None
        try:
            async with asyncio.timeout(READ_TIMEOUT):
                response = await self.hass.services.async_call(
                    ESPHOME_DOMAIN,
                    service,
                    {"teil": part, "ab": start},
                    blocking=True,
                    return_response=True,
                )
        except (HomeAssistantError, vol.Invalid, TimeoutError) as err:
            raise ReadError(f"{node.name}: Diagnose nicht lesbar ({err!r})") from err
        if not isinstance(response, dict) or "jetzt" not in response or "fehler" in response:
            raise ReadError(f"{node.name}: unerwartete Antwort auf Diagnose „{part}“")
        return response

    async def async_live(self, node: Node) -> dict[str, Any]:
        """Augenblickswerte mit den Schlüsseln der Karte; unbekannte sind None."""
        async with self._locks.setdefault(node.mac, asyncio.Lock()):
            now = self.hass.loop.time()
            if (cached := self._live.get(node.mac)) is not None and now - cached[0] < LIVE_CACHE:
                return cached[1]
            response = await self._async_call(node, "live")
            values = {key: response[name] for name, key in LIVE_KEYS.items() if name in response}
            self._live[node.mac] = (self.hass.loop.time(), values)
            return values

    async def _async_read(self, node: Node, part: str, start: int) -> _Read:
        """Sätze ab Nummer ``start`` blockweise lesen."""
        record, _columns, decode = PARTS[part]
        result = _Read([], start, 0.0)
        for _ in range(MAX_BLOCKS):
            async with self._locks.setdefault(node.mac, asyncio.Lock()):
                response = await self._async_call(node, part, start)
            received = dt_util.utcnow()
            try:
                size, first, following, end = (int(response[k]) for k in ("satz", "ab", "naechster", "ende"))
                data = base64.b64decode(response["daten"], validate=True)
                if size < record.size or len(data) != (following - first) * size:
                    raise ValueError("Länge")
                for index in range(following - first):
                    raw = record.unpack_from(data, index * size)
                    age = self._age(part, response, raw, end - 1 - first - index)
                    result.rows.append([self._time(received, age), *decode(raw)])
                result.booted = received.timestamp() - int(response["jetzt"])
            except (KeyError, TypeError, ValueError, binascii.Error, struct.error) as err:
                raise ReadError(f"{node.name}: Diagnose „{part}“ unverständlich ({err!r})") from err
            result.following = min(following, end)
            if following >= end or following <= start:
                break
            start = following
        return result

    async def async_part(self, node: Node, part: str) -> dict[str, Any]:
        """Alle Sätze eines Teils: {"spalten": […], "werte": [[Zeit, …], …]}."""
        return {"spalten": PARTS[part][1], "werte": (await self._async_read(node, part, 0)).rows}

    async def async_recent(
        self, node: Node, part: str, stand: str | None = None, after: str | None = None
    ) -> dict[str, Any]:
        """Teil für die Karte. Vom Knoten kommen nur Sätze, die hier noch fehlen.

        ``stand`` und ``after`` (Zeit des letzten Satzes) aus der vorigen Antwort. Passt der Stand noch,
        kommt nur Neueres. Nach einem Neustart des Knotens wechselt der Stand, und es kommt wieder alles.
        """
        key = (node.mac, part)
        async with self._part_locks.setdefault(key, asyncio.Lock()):
            buffer = self._buffers.get(key)
            now = self.hass.loop.time()
            if buffer is None or now - buffer.read_at >= PART_CACHE:
                read = await self._async_read(node, part, buffer.following if buffer else 0)
                if buffer is not None and (
                    read.following < buffer.following or abs(read.booted - buffer.booted) > BOOT_TOLERANCE
                ):
                    buffer = None
                    read = await self._async_read(node, part, 0)
                if buffer is None:
                    buffer = _Buffer(stand=uuid4().hex, rows=[])
                    self._buffers[key] = buffer
                buffer.rows.extend(read.rows)
                oldest = (dt_util.utcnow() - KEEP).isoformat()
                buffer.rows = [row for row in buffer.rows if row[0] >= oldest]
                buffer.following, buffer.booted = read.following, read.booted
                buffer.read_at = self.hass.loop.time()
            complete = after is None or stand != buffer.stand
            return {
                "stand": buffer.stand,
                "vollstaendig": complete,
                "spalten": PARTS[part][1],
                "werte": [row for row in buffer.rows if complete or row[0] > after],
            }

    @staticmethod
    def _age(part: str, response: dict[str, Any], raw: tuple[int, ...], from_end: int) -> int:
        """Alter eines Satzes in Sekunden."""
        if part == "phasen":
            # die Uhr des Knotens läuft nach 2^32 ms (49,7 Tage) über
            return (int(response["jetzt"]) - raw[0]) % (2**32 // 1000)
        return int(response["alter"]) + from_end * int(response["takt"])

    @staticmethod
    def _time(received: datetime, age: int) -> str:
        return (received - timedelta(seconds=age)).replace(microsecond=0).isoformat()

    async def async_all(self, node: Node) -> dict[str, Any]:
        """Livewerte und alle Teile für den Diagnose-Download; Fehler stehen im Ergebnis."""
        result: dict[str, Any] = {}
        try:
            result["live"] = await self.async_live(node)
            for part in PARTS:
                result[part] = await self.async_part(node, part)
        except ReadError as err:
            result["fehler"] = str(err)
        return result
