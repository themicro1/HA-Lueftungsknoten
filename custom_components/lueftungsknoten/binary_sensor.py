"""Binärsensoren: Warnungen im Haus, je Stockwerk Adresskonflikt und Busproblem."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant, callback

from .entity import LueftungsEntity
from .hub import LueftungsHub

if TYPE_CHECKING:
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback  # ab HA 2025.2

    from . import LueftungsConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LueftungsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Binärsensoren anlegen."""
    hub = entry.runtime_data
    async_add_entities([WarningSensor(hub)])

    @callback
    def add_floors(floors: dict[str, str]) -> None:
        async_add_entities(
            sensor(hub, floor, name)
            for floor, name in floors.items()
            for sensor in (AddressConflictSensor, BusProblemSensor)
        )

    entry.async_on_unload(hub.async_track_floors(add_floors))


class WarningSensor(LueftungsEntity, BinarySensorEntity):
    """Irgendein Knoten oder Bus hat ein Problem; Attribut "warnungen" listet alle."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, hub: LueftungsHub) -> None:
        """Sensor am Gerät Haus."""
        super().__init__(hub, "warning")

    @property
    def is_on(self) -> bool:
        """Problem vorhanden (reine Hinweise wie alte Firmware zählen nicht)."""
        return self.hub.has_problem()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Alle Warnungen."""
        return {"warnungen": self.hub.all_warnings()}


class AddressConflictSensor(LueftungsEntity, BinarySensorEntity):
    """Ein Knoten des Stockwerks meldet einen Adresskonflikt."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, hub: LueftungsHub, floor: str, floor_name: str) -> None:
        """Sensor am Gerät des Stockwerks."""
        super().__init__(hub, "address_conflict", floor, floor_name)
        self._floor = floor

    @property
    def available(self) -> bool:
        """Nur mit verbundenen Knoten."""
        return any(n.available(self.hub.hass) for n in self.hub.nodes_on_floor(self._floor))

    @property
    def is_on(self) -> bool:
        """Adresskonflikt."""
        return any(n.is_on(self.hub.hass, "address_conflict") for n in self.hub.nodes_on_floor(self._floor))


class BusProblemSensor(LueftungsEntity, BinarySensorEntity):
    """Kein oder mehr als ein Koordinator auf dem Stockwerk."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, hub: LueftungsHub, floor: str, floor_name: str) -> None:
        """Sensor am Gerät des Stockwerks."""
        super().__init__(hub, "bus_problem", floor, floor_name)
        self._floor = floor

    @property
    def available(self) -> bool:
        """Nur mit verbundenen Knoten."""
        return any(n.available(self.hub.hass) for n in self.hub.nodes_on_floor(self._floor))

    @property
    def is_on(self) -> bool:
        """Busproblem."""
        return bool(self.hub.floor_warnings(self._floor))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Welches Problem, Zahl der Koordinatoren."""
        return {
            "warnungen": self.hub.floor_warnings(self._floor),
            "koordinatoren": [n.name for n in self.hub.coordinators(self._floor)],
        }
