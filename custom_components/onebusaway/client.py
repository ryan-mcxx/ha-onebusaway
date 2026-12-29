"""Construction of the OneBusAway SDK client."""

from onebusaway import AsyncOnebusawaySDK

from homeassistant.core import HomeAssistant
from homeassistant.helpers.httpx_client import get_async_client


def normalize_url(url: str) -> str:
    """Return the server root, which the SDK appends /api/where/... to."""
    return url.strip().rstrip("/").removesuffix("/api")


def create_client(hass: HomeAssistant, url: str, api_key: str) -> AsyncOnebusawaySDK:
    """Create a client that shares Home Assistant's HTTP session."""
    return AsyncOnebusawaySDK(
        api_key=api_key,
        base_url=url,
        http_client=get_async_client(hass),
        timeout=10.0,
    )
