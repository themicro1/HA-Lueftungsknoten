"""Gemeinsame Basis der Entitäten."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, HOUSE_SCOPE, VERSION
from .hub import LueftungsHub

# Neuere HA-Versionen verlangen die Geräte-ID (via_device_id), ältere kennen nur via_device
_HAS_VIA_DEVICE_ID = "via_device_id" in DeviceInfo.__annotations__


def house_device(hub: LueftungsHub) -> dict[str, Any]:
    """Angaben zum Gerät "Haus"."""
    return {
        "identifiers": {(DOMAIN, f"{hub.entry.entry_id}_{HOUSE_SCOPE}")},
        "translation_key": "house",
        "entry_type": DeviceEntryType.SERVICE,
        "manufacturer": "Lüftungsknoten",
        "model": "Hausübersicht",
        "sw_version": VERSION,
    }


def async_register_house(hub: LueftungsHub) -> None:
    """Gerät "Haus" anlegen, bevor Stockwerke darauf verweisen."""
    device = dr.async_get(hub.hass).async_get_or_create(
        config_entry_id=hub.entry.entry_id, **house_device(hub)
    )
    hub.house_device_id = device.id


def _via_house(hub: LueftungsHub) -> dict[str, Any]:
    """Verweis eines Stockwerks auf das Gerät "Haus"."""
    if _HAS_VIA_DEVICE_ID:
        return {"via_device_id": hub.house_device_id}
    return {"via_device": (DOMAIN, f"{hub.entry.entry_id}_{HOUSE_SCOPE}")}


class LueftungsEntity(Entity):
    """Entität am Gerät "Haus" (floor=None) oder an einem Stockwerk."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self, hub: LueftungsHub, key: str, floor: str | None = None, floor_name: str | None = None
    ) -> None:
        """Entität für ``key`` (Übersetzungsschlüssel); ``floor_name`` = Name des Stockwerks am Gerät."""
        self.hub = hub
        self.floor = floor
        self._attr_translation_key = key
        scope = floor or HOUSE_SCOPE
        self._attr_unique_id = f"{hub.entry.entry_id}_{scope}_{key}"
        if floor is None:
            self._attr_device_info = DeviceInfo(**house_device(hub))
        else:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{hub.entry.entry_id}_{floor}")},
                translation_key="floor",
                translation_placeholders={"floor": floor_name or floor},
                entry_type=DeviceEntryType.SERVICE,
                manufacturer="Lüftungsknoten",
                model="Bus",
                sw_version=VERSION,
                **_via_house(hub),
            )

    async def async_added_to_hass(self) -> None:
        """Bei jeder Änderung im Hub neu schreiben (HA verwirft unveränderte Zustände)."""
        self.async_on_remove(self.hub.async_add_listener(self.async_write_ha_state))
