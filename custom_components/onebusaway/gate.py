"""Pacing and 401 tracking shared by everything using one server and API key."""

import asyncio
from collections import Counter

from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, REQUEST_SPACING_SECONDS


class RequestGate:
    """Space out request starts and count consecutive 401s for each stop.

    This lives in hass.data so that the counts survive entry reloads.
    """

    def __init__(self) -> None:
        """Initialize."""
        self.unauthorized: Counter[str] = Counter()
        self._lock = asyncio.Lock()
        self._next_start = 0.0

    async def wait(self) -> None:
        """Wait for this request's turn."""
        async with self._lock:
            loop = asyncio.get_running_loop()
            if (delay := self._next_start - loop.time()) > 0:
                await asyncio.sleep(delay)
            self._next_start = loop.time() + REQUEST_SPACING_SECONDS


GATES: HassKey[dict[tuple[str, str], RequestGate]] = HassKey(DOMAIN)


def get_gate(hass: HomeAssistant, url: str, api_key: str) -> RequestGate:
    """Return the gate for a server and key."""
    gates = hass.data.setdefault(GATES, {})
    if (url, api_key) not in gates:
        gates[url, api_key] = RequestGate()
    return gates[url, api_key]
