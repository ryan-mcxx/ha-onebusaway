"""Data update coordinator for OneBusAway."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Any

from onebusaway import APIError, AuthenticationError, PermissionDeniedError

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import create_client
from .const import (
    ARRIVAL_WINDOW_MINUTES,
    CONF_ROUTES,
    CONF_STOP_ID,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    POLLING_TIERS,
    UNAUTHORIZED_LIMIT,
    UNAUTHORIZED_RETRY_INTERVAL,
)
from .gate import get_gate

_LOGGER = logging.getLogger(__name__)


@dataclass
class Arrival:
    """A single upcoming arrival."""

    arrival_time: datetime
    route: str | None
    headsign: str | None
    arrival_type: str
    schedule_deviation_minutes: float | None
    scheduled_time: datetime | None
    occupancy_status: str | None
    stops_away: int | None
    distance_from_stop_meters: int | None
    vehicle_id: str | None
    trip_id: str | None
    last_update: datetime | None
    vehicle_latitude: float | None
    vehicle_longitude: float | None


def _timestamp(milliseconds: int | None) -> datetime | None:
    """Convert an API time, where 0 or missing means unknown."""
    if not milliseconds:
        return None
    return dt_util.utc_from_timestamp(milliseconds / 1000)


def _parse_arrival(item: Any, arrival_time: datetime) -> Arrival:
    """Build an arrival. Servers may leave out or blank any of the extras."""
    predicted = item.predicted_arrival_time
    scheduled = item.scheduled_arrival_time
    trip_id = getattr(item, "trip_id", None) or None
    status = getattr(item, "trip_status", None)
    position = getattr(status, "position", None)
    occupancy = getattr(item, "occupancy_status", None)
    # The vehicle may still be finishing an earlier trip, with different riders.
    if not occupancy and getattr(status, "active_trip_id", None) == trip_id:
        occupancy = getattr(status, "occupancy_status", None)
    distance = getattr(item, "distance_from_stop", None)
    return Arrival(
        arrival_time=arrival_time,
        route=item.route_short_name,
        headsign=item.trip_headsign,
        arrival_type="predicted" if predicted else "scheduled",
        schedule_deviation_minutes=(
            round((predicted - scheduled) / 60000, 1)
            if predicted and scheduled
            else None
        ),
        scheduled_time=_timestamp(scheduled),
        occupancy_status=occupancy or None,
        stops_away=getattr(item, "number_of_stops_away", None),
        distance_from_stop_meters=None if distance is None else round(distance),
        vehicle_id=getattr(item, "vehicle_id", None) or None,
        trip_id=trip_id,
        last_update=_timestamp(getattr(item, "last_update_time", None)),
        vehicle_latitude=getattr(position, "lat", None),
        vehicle_longitude=getattr(position, "lon", None),
    )


@dataclass
class Situation:
    """A service alert affecting a stop."""

    summary: str
    description: str
    url: str


@dataclass
class OneBusAwayData:
    """Data for one stop."""

    arrivals: list[Arrival]
    situations: list[Situation]


type OneBusAwayConfigEntry = ConfigEntry[dict[str, OneBusAwayCoordinator]]


class OneBusAwayCoordinator(DataUpdateCoordinator[OneBusAwayData]):
    """Fetch arrivals for one stop, polling faster as a vehicle approaches."""

    config_entry: OneBusAwayConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: OneBusAwayConfigEntry,
        subentry: ConfigSubentry,
    ) -> None:
        """Initialize."""
        self.stop_id: str = subentry.data[CONF_STOP_ID]
        self.routes: set[str] = set(subentry.data.get(CONF_ROUTES, []))
        self.next_refresh: datetime | None = None
        self.client = create_client(
            hass, config_entry.data[CONF_URL], config_entry.data[CONF_API_KEY]
        )
        self.gate = get_gate(
            hass, config_entry.data[CONF_URL], config_entry.data[CONF_API_KEY]
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{self.stop_id}",
            update_interval=DEFAULT_UPDATE_INTERVAL,
        )

    async def _async_update_data(self) -> OneBusAwayData:
        """Fetch data from OneBusAway."""
        await self.gate.wait()
        try:
            response = await self.client.arrival_and_departure.list(
                self.stop_id, minutes_after=ARRIVAL_WINDOW_MINUTES
            )
        except (AuthenticationError, PermissionDeniedError) as err:
            self.gate.unauthorized[self.stop_id] += 1
            if self.gate.unauthorized[self.stop_id] >= UNAUTHORIZED_LIMIT:
                raise ConfigEntryAuthFailed("Invalid API key") from err
            self.update_interval = UNAUTHORIZED_RETRY_INTERVAL
            raise UpdateFailed("Request rejected, will try again") from err
        except APIError as err:
            raise UpdateFailed(f"Error fetching OneBusAway data: {err}") from err

        del self.gate.unauthorized[self.stop_id]

        if response.data is None:
            raise UpdateFailed(f"OneBusAway returned no data: {response.text}")

        now = dt_util.utcnow()
        arrivals: list[Arrival] = []
        for item in response.data.entry.arrivals_and_departures:
            if self.routes and item.route_id not in self.routes:
                continue
            predicted = item.predicted_arrival_time
            scheduled = item.scheduled_arrival_time
            # A prediction of 0 means there is no real-time data.
            if not (timestamp := predicted or scheduled):
                continue
            arrival_time = dt_util.utc_from_timestamp(timestamp / 1000)
            if arrival_time <= now:
                continue
            arrivals.append(_parse_arrival(item, arrival_time))
        arrivals.sort(key=lambda arrival: arrival.arrival_time)

        self.update_interval = self._interval_for(arrivals, now)
        self.next_refresh = now + self.update_interval

        references = response.data.references
        return OneBusAwayData(
            arrivals=arrivals,
            situations=[
                Situation(
                    summary=(s.summary and s.summary.value) or "",
                    description=(s.description and s.description.value) or "",
                    url=(s.url and s.url.value) or "",
                )
                for s in (references and references.situations) or []
            ],
        )

    @staticmethod
    def _interval_for(arrivals: list[Arrival], now: datetime) -> timedelta:
        """Return the polling interval based on the next arrival."""
        if arrivals:
            until_next = arrivals[0].arrival_time - now
            for threshold, interval in POLLING_TIERS:
                if until_next <= threshold:
                    return interval
        return DEFAULT_UPDATE_INTERVAL
