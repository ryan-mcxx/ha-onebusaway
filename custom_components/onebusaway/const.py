"""Constants for the OneBusAway integration."""

from datetime import timedelta

DOMAIN = "onebusaway"

CONF_ROUTES = "routes"
CONF_STOP_ID = "stop_id"
CONF_STOP_NAME = "stop_name"

SUBENTRY_TYPE_STOP = "stop"

DEFAULT_URL = "https://api.pugetsound.onebusaway.org"
ATTRIBUTION = "Data provided by OneBusAway"

ARRIVAL_WINDOW_MINUTES = 120
# Some servers answer 401 when throttling, so pace requests and confirm a 401.
REQUEST_SPACING_SECONDS = 1.0
UNAUTHORIZED_LIMIT = 2
UNAUTHORIZED_RETRY_INTERVAL = timedelta(seconds=60)
DEFAULT_UPDATE_INTERVAL = timedelta(seconds=300)
# (next arrival is at most this far away, poll this often)
POLLING_TIERS = (
    (timedelta(minutes=3), timedelta(seconds=30)),
    (timedelta(minutes=6), timedelta(seconds=60)),
    (timedelta(minutes=10), timedelta(seconds=90)),
    (timedelta(minutes=15), timedelta(seconds=180)),
)
