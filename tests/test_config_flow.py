"""Test the config flows."""

import httpx
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import respx

from custom_components.onebusaway.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import (
    ARRIVALS_URL,
    STOP_ID,
    STOP_RESPONSE,
    STOP_URL,
    TIME_URL,
    URL,
    arrivals_response,
    envelope,
)

INPUT = {"url": f"{URL}/api/", "api_key": "key"}
TIME = envelope({"entry": {"time": 0}, "references": {}})


def mock_error(route: respx.Route, failure: int | Exception) -> None:
    """Make a route fail with a status code or exception."""
    if isinstance(failure, Exception):
        route.mock(side_effect=failure)
    else:
        route.respond(failure, headers={"retry-after-ms": "1"})


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (401, "invalid_auth"),
        (404, "cannot_connect"),
        (httpx.ConnectError("down"), "cannot_connect"),
    ],
)
@respx.mock
async def test_user_flow(hass: HomeAssistant, failure, error) -> None:
    """Errors are shown, then the flow recovers."""
    route = respx.get(TIME_URL)
    mock_error(route, failure)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["errors"] == {"base": error}

    route.mock(return_value=httpx.Response(200, json=TIME))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"url": URL, "api_key": "key"}


async def test_duplicate_server(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """The same server and key cannot be added twice."""
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=INPUT
    )
    assert result["reason"] == "already_configured"


@respx.mock
async def test_reauth(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """A new key replaces the old one."""
    entry.add_to_hass(hass)
    route = respx.get(TIME_URL)
    route.respond(401)
    respx.get(ARRIVALS_URL).respond(json=arrivals_response([]))
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"api_key": "bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    route.respond(json=TIME)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"api_key": "new"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reauth_successful"
    assert entry.data["api_key"] == "new"


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (401, "invalid_auth"),
        (404, "invalid_stop"),
        (500, "cannot_connect"),
        (RuntimeError("boom"), "cannot_connect"),
    ],
)
@respx.mock
async def test_add_stop(hass: HomeAssistant, failure, error) -> None:
    """Add a stop after an error, then reject a duplicate."""
    entry = MockConfigEntry(
        domain=DOMAIN, version=2, data={"url": URL, "api_key": "key"}
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    route = respx.get(STOP_URL)
    mock_error(route, failure)
    respx.get(ARRIVALS_URL).respond(json=arrivals_response([]))

    flows = hass.config_entries.subentries
    result = await flows.async_init(
        (entry.entry_id, "stop"), context={"source": SOURCE_USER}
    )
    result = await flows.async_configure(result["flow_id"], {"stop_id": STOP_ID})
    assert result["errors"] == {"base": error}

    route.mock(return_value=httpx.Response(200, json=STOP_RESPONSE))
    result = await flows.async_configure(result["flow_id"], {"stop_id": STOP_ID})
    assert result["step_id"] == "routes"
    result = await flows.async_configure(result["flow_id"], {"routes": ["40_100479"]})
    await hass.async_block_till_done()
    assert result["title"] == "Westlake (N)"
    assert result["data"]["routes"] == ["40_100479"]

    result = await flows.async_init(
        (entry.entry_id, "stop"), context={"source": SOURCE_USER}
    )
    result = await flows.async_configure(result["flow_id"], {"stop_id": STOP_ID})
    assert result["reason"] == "already_configured"
