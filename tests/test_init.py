"""Test setup, sensors and migration."""

from unittest.mock import patch

import httpx
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import respx

from custom_components.onebusaway.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import (
    ARRIVALS_URL,
    NOW_MS,
    STOP_ID,
    URL,
    arrival,
    arrivals_response,
)

pytestmark = pytest.mark.freeze_time("2026-01-01 12:00:00+00:00")


@pytest.fixture(autouse=True)
def no_retry_delay():
    """Skip the SDK's retry backoff, which a frozen clock would stall."""
    with patch("onebusaway._base_client.anyio.sleep"):
        yield


def state(hass: HomeAssistant, key: str):
    """Return the state of a sensor by its key."""
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{URL}_{STOP_ID}-{key}"
    )
    return hass.states.get(entity_id)


async def setup(hass, entry):
    """Set up the entry."""
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@respx.mock
async def test_sensors(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Sensors reflect sorted, future arrivals and alerts."""
    situation = {
        "summary": {"value": "Detour"},
        "url": {"value": "https://example.com"},
        "description": {"value": "Stops closed:\r\nPine St"},
    }
    respx.get(ARRIVALS_URL).respond(
        json=arrivals_response(
            [arrival(20, predicted=False), arrival(4), arrival(-5)], [situation]
        )
    )
    await setup(hass, entry)

    first = state(hass, "next_arrival")
    assert first.entity_id == f"sensor.onebusaway_{STOP_ID.lower()}_next_arrival"
    assert first.state == "2026-01-01T12:05:00+00:00"
    assert first.attributes["arrival_type"] == "predicted"
    assert first.attributes["icon"] == "mdi:rss"
    assert state(hass, "second_arrival").attributes["icon"] == "mdi:timetable"
    assert state(hass, "third_arrival").attributes["icon"] == "mdi:train-bus"
    assert first.attributes["schedule_deviation_minutes"] == 1.0
    assert state(hass, "second_arrival").attributes["arrival_type"] == "scheduled"
    assert state(hass, "third_arrival").state == "unknown"
    assert state(hass, "next_arrival_route").state == "479"
    assert state(hass, "next_arrival_destination").state == "Lynnwood"
    alerts = state(hass, "situations")
    assert alerts.state == "1"
    assert "**[Detour](https://example.com)**" in alerts.attributes["markdown_content"]
    assert "  - Pine St" in alerts.attributes["markdown_content"]
    # 5 minutes away: poll every 60 seconds
    assert state(hass, "next_refresh").state == "2026-01-01T12:01:00+00:00"

    assert await hass.config_entries.async_unload(entry.entry_id)


@respx.mock
async def test_route_filter(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Only selected routes are shown."""
    entry.add_to_hass(hass)
    subentry = next(iter(entry.subentries.values()))
    hass.config_entries.async_update_subentry(
        entry, subentry, data={**subentry.data, "routes": ["1_200"]}
    )
    respx.get(ARRIVALS_URL).respond(
        json=arrivals_response([arrival(4), arrival(8, route="1_200")])
    )
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert state(hass, "next_arrival_route").state == "200"
    assert state(hass, "second_arrival").state == "unknown"


@respx.mock
async def test_unavailable_and_recovery(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """Entities become unavailable on errors and recover."""
    route = respx.get(ARRIVALS_URL)
    route.respond(json=arrivals_response([arrival(4)]))
    await setup(hass, entry)
    coordinator = next(iter(entry.runtime_data.values()))

    route.mock(side_effect=httpx.ConnectError("down"))
    await coordinator.async_refresh()
    assert state(hass, "next_arrival").state == "unavailable"

    route.mock(return_value=httpx.Response(200, json=arrivals_response([])))
    await coordinator.async_refresh()
    assert state(hass, "next_arrival").state == "unknown"


@respx.mock
async def test_server_error_at_setup(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    """The entry loads and the stop is unavailable until the server answers."""
    respx.get(ARRIVALS_URL).respond(500, headers={"retry-after-ms": "1"})
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert state(hass, "next_arrival").state == "unavailable"
    assert state(hass, "next_arrival").attributes["icon"] == "mdi:train-bus"


@respx.mock
async def test_single_401_recovers(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """One 401 is retried without asking for a new key."""
    route = respx.get(ARRIVALS_URL)
    route.respond(401)
    await setup(hass, entry)
    coordinator = next(iter(entry.runtime_data.values()))
    assert coordinator.update_interval.total_seconds() == 60
    assert not hass.config_entries.flow.async_progress()

    route.respond(json=arrivals_response([arrival(4)]))
    await coordinator.async_refresh()
    route.respond(401)
    await coordinator.async_refresh()
    assert not hass.config_entries.flow.async_progress()


@respx.mock
@pytest.mark.parametrize("reload", [False, True])
async def test_two_401s_start_reauth(
    hass: HomeAssistant, entry: MockConfigEntry, reload: bool
) -> None:
    """A repeated 401 starts reauthentication, even across a reload."""
    respx.get(ARRIVALS_URL).respond(401)
    await setup(hass, entry)
    if reload:
        await hass.config_entries.async_reload(entry.entry_id)
    else:
        await next(iter(entry.runtime_data.values())).async_refresh()
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert flows[0]["context"]["source"] == "reauth"


@respx.mock
async def test_arrival_attributes(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Vehicle details are exposed, and blank values become None."""
    full = arrival(4) | {
        "tripId": "1_694055831",
        "vehicleId": "1_6231",
        "occupancyStatus": "EMPTY",
        "numberOfStopsAway": 2,
        "distanceFromStop": 812.6,
        "lastUpdateTime": NOW_MS,
        "tripStatus": {"position": {"lat": 47.6038, "lon": -122.3336}},
    }
    blank = arrival(9, predicted=False) | {"occupancyStatus": "", "vehicleId": ""}
    respx.get(ARRIVALS_URL).respond(json=arrivals_response([full, blank]))
    await setup(hass, entry)

    first = state(hass, "next_arrival").attributes
    assert first["occupancy_status"] == "EMPTY"
    assert first["stops_away"] == 2
    assert first["distance_from_stop_meters"] == 813
    assert first["vehicle_id"] == "1_6231"
    assert first["vehicle_latitude"] == 47.6038
    second = state(hass, "second_arrival").attributes
    assert second["occupancy_status"] is None
    assert second["vehicle_id"] is None
    assert second["vehicle_latitude"] is None
