"""Taste am Gerät "Haus": Firmware aller Knoten aktualisieren."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant

from .entity import LueftungsEntity
from .firmware import DATA_FIRMWARE, FirmwareError
from .hub import LueftungsHub

if TYPE_CHECKING:
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback  # ab HA 2025.2

    from . import LueftungsConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LueftungsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Taste anlegen."""
    async_add_entities([UpdateAllButton(entry.runtime_data)])


class UpdateAllButton(LueftungsEntity, ButtonEntity):
    """Einmal bauen, dann alle verbundenen Knoten mit älterer Firmware nacheinander."""

    _attr_device_class = ButtonDeviceClass.UPDATE
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hub: LueftungsHub) -> None:
        """Taste am Gerät Haus."""
        super().__init__(hub, "update_all")
        self._manager = hub.hass.data[DATA_FIRMWARE]

    def _pending(self) -> list[str]:
        return [mac for mac, node in self.hub.nodes.items() if self._manager.pending(node)]

    @property
    def available(self) -> bool:
        """Nur, wenn es etwas zu aktualisieren gibt."""
        return bool(self._pending())

    async def async_added_to_hass(self) -> None:
        """Auch auf neue Firmware und laufende Updates reagieren."""
        await super().async_added_to_hass()
        self.async_on_remove(self._manager.async_add_listener(self.async_write_ha_state))

    async def async_press(self) -> None:
        """Alle aktualisieren."""
        if not (macs := self._pending()):
            raise FirmwareError("firmware_nothing_to_do")
        await self._manager.async_install(macs)
