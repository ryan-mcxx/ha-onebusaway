"""The OneBusAway integration."""

import asyncio

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import SUBENTRY_TYPE_STOP
from .coordinator import OneBusAwayConfigEntry, OneBusAwayCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: OneBusAwayConfigEntry) -> bool:
    """Set up OneBusAway from a config entry."""
    coordinators = {
        subentry_id: OneBusAwayCoordinator(hass, entry, subentry)
        for subentry_id, subentry in entry.subentries.items()
        if subentry.subentry_type == SUBENTRY_TYPE_STOP
    }
    # A failing stop must not block the others. Each one retries on its own.
    await asyncio.gather(*(c.async_refresh() for c in coordinators.values()))

    entry.runtime_data = coordinators
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Reload when stops are added or removed.
    entry.async_on_unload(entry.add_update_listener(async_update_entry))
    return True


async def async_update_entry(hass: HomeAssistant, entry: OneBusAwayConfigEntry) -> None:
    """Reload after the entry or its subentries change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: OneBusAwayConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
