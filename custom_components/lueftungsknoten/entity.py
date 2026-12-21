"""Gemeinsame Basis der Entitäten."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, FLOORS, VERSION
from .hub import LueftungsHub


class LueftungsEntity(Entity):
    """Entität am Gerät "Haus" (floor=None) oder an einem Stockwerk."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: LueftungsHub, key: str, floor: str | None = None) -> None:
        """Entität für ``key`` (Übersetzungsschlüssel)."""
        self.hub = hub
        self.floor = floor
        self._attr_translation_key = key
        scope = floor or "house"
        self._attr_unique_id = f"{hub.entry.entry_id}_{scope}_{key}"
        if floor is None:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{hub.entry.entry_id}_house")},
                translation_key="house",
                entry_type=DeviceEntryType.SERVICE,
                manufacturer="Lüftungsknoten",
                model="Hausübersicht",
                sw_version=VERSION,
            )
        else:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{hub.entry.entry_id}_{floor}")},
                translation_key="floor",
                translation_placeholders={"floor": FLOORS[floor]},
                entry_type=DeviceEntryType.SERVICE,
                manufacturer="Lüftungsknoten",
                model="Bus",
                via_device=(DOMAIN, f"{hub.entry.entry_id}_house"),
                sw_version=VERSION,
            )

    async def async_added_to_hass(self) -> None:
        """Bei jeder Änderung im Hub neu schreiben (HA verwirft unveränderte Zustände)."""
        self.async_on_remove(self.hub.async_add_listener(self.async_write_ha_state))
