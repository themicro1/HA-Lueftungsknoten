"""Update-Entität je Knoten: Firmware aus dem ESPHome Device Builder."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.update import UpdateDeviceClass, UpdateEntity, UpdateEntityFeature
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntry, ConfigEntryChange
from homeassistant.const import CONF_MAC
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, SIGNAL_UPDATED
from .entries import is_node_entry, loaded_hub
from .firmware import DATA_FIRMWARE
from .node import Node

if TYPE_CHECKING:
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback  # ab HA 2025.2

    from . import LueftungsConfigEntry

PARALLEL_UPDATES = 0  # die Reihenfolge regelt der FirmwareManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LueftungsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Entität des Knotens anlegen."""
    async_add_entities([NodeFirmware(hass, entry.data[CONF_MAC])])


class NodeFirmware(UpdateEntity):
    """Firmware eines Knotens; installiert wird nur auf Anforderung."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_translation_key = "firmware"
    _attr_title = "Lüftungsknoten"
    _attr_release_url = "https://github.com/themicro1/Lueftungsknoten/blob/main/CHANGELOG.md"

    def __init__(self, hass: HomeAssistant, mac: str) -> None:
        """Entität am Gerät des Knotens."""
        self._mac = mac
        self._manager = hass.data[DATA_FIRMWARE]
        self._attr_unique_id = f"{mac}_firmware"
        # Nur die Verbindung: Vor HA 2026.8 teilt sich der Knoten das Gerät mit ESPHome
        self._attr_device_info = DeviceInfo(connections={(dr.CONNECTION_NETWORK_MAC, mac)})

    @property
    def _node(self) -> Node | None:
        hub = loaded_hub(self.hass)
        return hub.nodes.get(self._mac) if hub else None

    @property
    def available(self) -> bool:
        """Knoten verbunden; während des Updates auch beim Neustart."""
        node = self._node
        return node is not None and (self._mac in self._manager.steps or node.available(self.hass))

    @property
    def supported_features(self) -> UpdateEntityFeature:
        """Installieren ab Firmware 2.12.0; ältere Knoten brauchen einmal ihre eigene Datei."""
        features = UpdateEntityFeature.PROGRESS
        if (node := self._node) is not None and self._manager.installable(node):
            features |= UpdateEntityFeature.INSTALL
        return features

    @property
    def installed_version(self) -> str | None:
        """Version auf dem Knoten."""
        return node.version_text(self.hass) if (node := self._node) else None

    @property
    def latest_version(self) -> str | None:
        """Version im Device Builder."""
        return self._manager.firmware.version if self._manager.firmware else None

    @property
    def in_progress(self) -> bool:
        """Knoten ist an der Reihe oder wartet."""
        return self._mac in self._manager.steps

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Laufender Schritt."""
        return {"schritt": self._manager.steps.get(self._mac)}

    async def async_added_to_hass(self) -> None:
        """Bei Änderungen am Knoten und am Update neu schreiben."""
        self.async_on_remove(self._manager.async_add_listener(self.async_write_ha_state))
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self.async_write_ha_state))

        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_CONFIG_ENTRY_CHANGED, self._on_entry_changed)
        )

    @callback
    def _on_entry_changed(self, _change: ConfigEntryChange, entry: ConfigEntry) -> None:
        """Haus geladen oder entladen: Der Hub meldet sich davor bzw. danach nicht."""
        if entry.domain == DOMAIN and not is_node_entry(entry):
            self.async_write_ha_state()

    async def async_update(self) -> None:
        """Aktion von Hand: „Nach Updates suchen“ in Home Assistant."""
        await self._manager.async_check()

    async def async_install(self, version: str | None, backup: bool, **kwargs: Any) -> None:
        """Bauen und auf diesen Knoten aufspielen."""
        await self._manager.async_install([self._mac])
