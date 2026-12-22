"""Integration Lüftungsknoten: sendet fehlende Werte an die Lüfterknoten und bündelt ihre Informationen."""

from __future__ import annotations

from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import CARD_URL, DOMAIN, HOUSE_SCOPE, VERSION
from .entity import async_register_house
from .hub import LueftungsHub
from .websocket import async_register_websocket

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type LueftungsConfigEntry = ConfigEntry[LueftungsHub]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Websocket-Befehle und Lovelace-Karte bereitstellen."""
    async_register_websocket(hass)
    await _async_register_card(hass)
    return True


async def _async_register_card(hass: HomeAssistant) -> None:
    """Karte ausliefern und automatisch laden (keine Ressource von Hand nötig)."""
    http = getattr(hass, "http", None)
    if http is None:
        return
    from homeassistant.components.http import StaticPathConfig  # noqa: PLC0415

    path = Path(__file__).parent / "frontend" / "lueftungsknoten-card.js"
    await http.async_register_static_paths([StaticPathConfig(CARD_URL, str(path), True)])
    if "frontend" in hass.config.components:
        from homeassistant.components.frontend import add_extra_js_url  # noqa: PLC0415

        add_extra_js_url(hass, f"{CARD_URL}?v={VERSION}")


async def async_setup_entry(hass: HomeAssistant, entry: LueftungsConfigEntry) -> bool:
    """Hub starten und Plattformen laden."""
    hub = LueftungsHub(hass, entry)
    await hub.async_setup()
    entry.runtime_data = hub
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    async_register_house(hub)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: LueftungsConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: LueftungsConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Gerät eines Stockwerks darf gelöscht werden, wenn dort kein Knoten mehr arbeitet."""
    hub = entry.runtime_data
    prefix = f"{entry.entry_id}_"
    scopes = {value.removeprefix(prefix) for domain, value in device.identifiers if domain == DOMAIN}
    if scopes & {HOUSE_SCOPE, *hub.floors()}:
        return False
    for scope in scopes:
        hub.forget_floor(scope)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: LueftungsConfigEntry) -> bool:
    """Entry entladen."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_unload()
    return unloaded
