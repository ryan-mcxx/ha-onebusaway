# OneBusAway Home Assistant Integration

Shows upcoming transit arrivals and service alerts from a [OneBusAway](https://onebusaway.org/) server.
Tested against mocked responses modelled on Puget Sound OneBusAway.

## Install

If you have `jvert/home-assistant-onebusaway` or a fork of it installed, first delete its entries in
Home Assistant and remove it from HACS. Both use the `onebusaway` domain, so only one can be installed.

1. In HACS, add `https://github.com/ryan-mcxx/ha-onebusaway` as a custom repository (type: Integration) and install **OneBusAway**.
2. Restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration > OneBusAway**.

| Parameter | Notes |
| :--- | :--- |
| Server URL | Keep the default for Puget Sound. |
| API key | For Puget Sound, request one from [Sound Transit](https://www.soundtransit.org/help-contacts/business-information/open-transit-data-otd). |

Then choose **Add stop** on the integration page. Enter the stop ID (shown in the address bar of the
[Puget Sound map](https://pugetsound.onebusaway.org/)) and optionally pick the routes to track.

## Entities

Each stop provides the next, second and third arrival (time, route and destination), a situations
(alerts) count and a diagnostic next refresh time. Arrival time sensors have `route_name`, `headsign`,
`arrival_type` (`predicted` or `scheduled`), `schedule_deviation_minutes`, `scheduled_time`,
`occupancy_status`, `stops_away`, `distance_from_stop_meters`, `vehicle_id`, `trip_id`, `last_update`,
`vehicle_latitude` and `vehicle_longitude` attributes. An attribute is empty when the server does not
report it.

Arrival time icons show the data source: a signal icon for real-time predictions and a timetable for
scheduled times.

Polling runs every 5 minutes, speeding up to every 30 seconds as the next arrival approaches.

## Dashboard example

Entity IDs are `sensor.onebusaway_<stop ID>_<sensor>`. Replace `40_55778` with your stop ID.

```yaml
type: markdown
content: "{{ state_attr('sensor.onebusaway_40_55778_situations', 'markdown_content') }}"
visibility:
  - condition: numeric_state
    entity: sensor.onebusaway_40_55778_situations
    above: 0
```

## Removal

Go to **Settings > Devices & services > OneBusAway**, open the menu on the entry and select **Delete**.
Then remove the repository from HACS and restart.

## Privacy note

The API key is sent in the request URL. Debug logs include it, so redact them before sharing.

## Credits

Started as a fork of [jvert/home-assistant-onebusaway](https://github.com/jvert/home-assistant-onebusaway).
