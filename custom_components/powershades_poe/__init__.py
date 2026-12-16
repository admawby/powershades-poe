from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import PowerShadesClient, PowerShadesError
from .coordinator import PowerShadesCoordinator

PLATFORMS = [Platform.COVER, Platform.SENSOR, Platform.BINARY_SENSOR]

type PowerShadesConfigEntry = ConfigEntry[PowerShadesCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: PowerShadesConfigEntry) -> bool:
    client = PowerShadesClient(entry.data[CONF_HOST], async_get_clientsession(hass))
    try:
        info = await client.device_info()
    except PowerShadesError as err:
        raise ConfigEntryNotReady(str(err)) from err

    coordinator = PowerShadesCoordinator(hass, client, info)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PowerShadesConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
