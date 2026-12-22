"""Sensoren: Hausübersicht und je Stockwerk Koordinator, Luftbilanz, Teilnehmer, Stärke."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback

from .entity import LueftungsEntity
from .hub import LueftungsHub

if TYPE_CHECKING:
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback  # ab HA 2025.2

    from . import LueftungsConfigEntry


@dataclass(frozen=True, kw_only=True)
class FloorSensorDescription(SensorEntityDescription):
    """Wert aus dem Koordinator des Stockwerks."""

    node_key: str | None = None


FLOOR_SENSORS: tuple[FloorSensorDescription, ...] = (
    FloorSensorDescription(key="coordinator", translation_key="coordinator"),
    FloorSensorDescription(
        key="air_balance",
        translation_key="air_balance",
        node_key="air_balance",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    FloorSensorDescription(
        key="participants",
        translation_key="participants",
        node_key="participants",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    FloorSensorDescription(
        key="floor_strength",
        translation_key="floor_strength",
        node_key="floor_strength",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LueftungsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen."""
    hub = entry.runtime_data
    async_add_entities([NodesSensor(hub), LastSendSensor(hub)])

    @callback
    def add_floors(floors: dict[str, str]) -> None:
        async_add_entities(
            FloorSensor(hub, floor, name, description)
            for floor, name in floors.items()
            for description in FLOOR_SENSORS
        )

    entry.async_on_unload(hub.async_track_floors(add_floors))


class NodesSensor(LueftungsEntity, SensorEntity):
    """Anzahl verbundener Knoten; Attribute: gesamt, mit Firmware ab 2.10.0."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"knoten"})

    def __init__(self, hub: LueftungsHub) -> None:
        """Sensor am Gerät Haus."""
        super().__init__(hub, "nodes_online")

    @property
    def native_value(self) -> int:
        """Verbundene Knoten."""
        return sum(1 for n in self.hub.nodes.values() if n.available(self.hub.hass))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Gesamtzahl und Knotenliste."""
        hass = self.hub.hass
        return {
            "gesamt": len(self.hub.nodes),
            "mit_raumlogik": sum(1 for n in self.hub.nodes.values() if n.firmware_ok(hass)),
            "knoten": [
                {
                    "name": n.name,
                    "version": n.version_text(hass),
                    "busrolle": n.role(hass),
                    "stockwerk": n.value(hass, "floor"),
                }
                for n in sorted(self.hub.nodes.values(), key=lambda n: n.name)
            ],
        }


class LastSendSensor(LueftungsEntity, SensorEntity):
    """Zeitpunkt der letzten erfolgreichen Sendung."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, hub: LueftungsHub) -> None:
        """Sensor am Gerät Haus."""
        super().__init__(hub, "last_send")

    @property
    def native_value(self) -> datetime | None:
        """Letzte Sendung."""
        return self.hub.last_send


class FloorSensor(LueftungsEntity, SensorEntity):
    """Wert eines Stockwerks, gelesen vom aktuellen Koordinator."""

    entity_description: FloorSensorDescription

    def __init__(
        self, hub: LueftungsHub, floor: str, floor_name: str, description: FloorSensorDescription
    ) -> None:
        """Sensor am Gerät des Stockwerks."""
        super().__init__(hub, description.key, floor, floor_name)
        self.entity_description = description
        assert self.floor is not None
        self._floor: str = self.floor

    @property
    def available(self) -> bool:
        """Nur mit Koordinator."""
        return self.hub.coordinator(self._floor) is not None

    @property
    def native_value(self) -> str | float | None:
        """Wert des Koordinators."""
        coordinator = self.hub.coordinator(self._floor)
        if coordinator is None:
            return None
        if self.entity_description.node_key is None:
            return coordinator.name
        return coordinator.number(self.hub.hass, self.entity_description.node_key)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Beim Koordinator-Sensor: Busrolle."""
        if self.entity_description.node_key is not None:
            return None
        coordinator = self.hub.coordinator(self._floor)
        return {"busrolle": coordinator.role(self.hub.hass) if coordinator else None}
