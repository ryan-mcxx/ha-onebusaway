"""Fixtures for OneBusAway tests."""

from types import MappingProxyType
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.onebusaway.const import DOMAIN
from homeassistant.config_entries import ConfigSubentryData

URL = "https://api.pugetsound.onebusaway.org"
STOP_ID = "40_55778"
ARRIVALS_URL = f"{URL}/api/where/arrivals-and-departures-for-stop/{STOP_ID}.json"
STOP_URL = f"{URL}/api/where/stop/{STOP_ID}.json"
TIME_URL = f"{URL}/api/where/current-time.json"
# 2026-01-01 12:00:00 UTC, in milliseconds
NOW_MS = 1767268800000


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow loading the custom integration."""


@pytest.fixture(autouse=True)
def no_request_spacing():
    """Don't pace requests in tests."""
    with patch("custom_components.onebusaway.gate.REQUEST_SPACING_SECONDS", 0):
        yield


def envelope(data):
    """Wrap data the way the API does."""
    return {
        "code": 200,
        "currentTime": NOW_MS,
        "text": "OK",
        "version": 2,
        "data": data,
    }


def arrival(minutes, *, route="40_100479", predicted=True):
    """Build an arrival the given number of minutes from now."""
    scheduled = NOW_MS + minutes * 60000
    return {
        "routeId": route,
        "routeShortName": route[-3:],
        "tripHeadsign": "Lynnwood",
        "scheduledArrivalTime": scheduled,
        "predictedArrivalTime": scheduled + 60000 if predicted else 0,
    }


def arrivals_response(arrivals, situations=()):
    """Build an arrivals response."""
    return envelope(
        {
            "entry": {"arrivalsAndDepartures": list(arrivals)},
            "references": {"situations": list(situations)},
        }
    )


STOP_RESPONSE = envelope(
    {
        "entry": {
            "id": STOP_ID,
            "name": "Westlake",
            "direction": "N",
            "routeIds": ["40_100479"],
        },
        "references": {
            "routes": [{"id": "40_100479", "shortName": "1 Line"}],
        },
    }
)


@pytest.fixture
def entry() -> MockConfigEntry:
    """Return an entry with one stop."""
    return MockConfigEntry(
        domain=DOMAIN,
        version=1,
        data={"url": URL, "api_key": "key"},
        subentries_data=[
            ConfigSubentryData(
                data=MappingProxyType(
                    {"stop_id": STOP_ID, "stop_name": "Westlake", "routes": []}
                ),
                subentry_type="stop",
                title="Westlake",
                unique_id=f"{URL}_{STOP_ID}",
            )
        ],
    )
