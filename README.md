# OneBusAway Home Assistant Integration

Shows upcoming transit arrivals and service alerts from a [OneBusAway](https://onebusaway.org/) server.
Tested against mocked responses modelled on Puget Sound OneBusAway.

## Install

If you have `jvert/home-assistant-onebusaway` or a fork of it installed, first delete its entries in
Home Assistant and remove it from HACS. Both use the `onebusaway` domain, so only one can be installed.

1. Add this repository to HACS and install **OneBusAway**.

   [![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ryan-mcxx&repository=ha-onebusaway&category=integration)

   Or add `https://github.com/ryan-mcxx/ha-onebusaway` in HACS as a custom repository (type: Integration).
2. Restart Home Assistant.
3. Add the integration.

   [![Open your Home Assistant instance and start setting up OneBusAway.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=onebusaway)

   Or go to **Settings > Devices & services > Add integration > OneBusAway**.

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

A section for a sections view that shows, for one stop, the next refresh time, any service alerts and
up to three arrivals with their delay and crowding. When there is nothing to show, it says
**No Upcoming Arrivals**.

It needs two custom cards from HACS. Install both, then reload your browser:

- [auto-entities](https://my.home-assistant.io/redirect/hacs_repository/?owner=thomasloven&repository=lovelace-auto-entities&category=plugin)
- [multiple-entity-row](https://my.home-assistant.io/redirect/hacs_repository/?owner=benct&repository=lovelace-multiple-entity-row&category=plugin)

To use it, edit your dashboard, add a section, open the section's editor, switch to YAML and paste.
Entity IDs are `sensor.onebusaway_<stop ID>_<sensor>`, so replace `40_55778` with your stop ID. The stop name
is filled in automatically. For more stops, repeat every card after the first heading.

```yaml
type: grid
cards:
  - type: heading
    icon: mdi:bus-multiple
    heading: Bus Status
    heading_style: title
  - type: markdown
    content: >-
      ### <ha-icon icon="mdi:bus-clock"></ha-icon> {{ device_name('sensor.onebusaway_40_55778_next_arrival') }}
    text_only: true
    grid_options:
      columns: 8
  - type: heading
    heading_style: subtitle
    grid_options:
      columns: 4
    badges:
      - type: entity
        show_state: true
        show_icon: true
        entity: sensor.onebusaway_40_55778_next_refresh
  - type: tile
    entity: sensor.onebusaway_40_55778_next_arrival
    name: No Upcoming Arrivals
    vertical: false
    hide_state: true
    grid_options:
      columns: full
      rows: 1
    visibility:
      - condition: or
        conditions:
          - condition: state
            entity: sensor.onebusaway_40_55778_next_arrival
            state: unavailable
          - condition: state
            entity: sensor.onebusaway_40_55778_next_arrival
            state: unknown
  - type: custom:auto-entities
    card:
      type: entities
    filter:
      template: |
        {% set ns = namespace(rows=[]) %}
        {% for which in ['next', 'second', 'third'] %}
          {% set id = 'sensor.onebusaway_40_55778_' ~ which ~ '_arrival' %}
          {% if states(id) not in ['unknown', 'unavailable'] %}
            {% set late = state_attr(id, 'schedule_deviation_minutes') %}
            {% set seats = state_attr(id, 'occupancy_status') %}
            {% if late is none %}
              {% set status = 'Scheduled' %}
            {% elif late | abs < 1 %}
              {% set status = 'On time' %}
            {% else %}
              {% set status = (late | abs | round | int) ~ (' min late' if late > 0 else ' min early') %}
            {% endif %}
            {% if seats %}
              {% set status = status ~ ' · ' ~ (seats | replace('_', ' ') | capitalize) %}
            {% endif %}
            {% set ns.rows = ns.rows + [{
              'type': 'custom:multiple-entity-row',
              'entity': id,
              'name': (state_attr(id, 'route_name') or 'Bus') ~ ' to ' ~ (state_attr(id, 'headsign') or 'Destination'),
              'format': 'relative',
              'secondary_info': status
            }] %}
          {% endif %}
        {% endfor %}
        {{ ns.rows }}
    visibility:
      - condition: state
        entity: sensor.onebusaway_40_55778_next_arrival
        state_not: unavailable
      - condition: state
        entity: sensor.onebusaway_40_55778_next_arrival
        state_not: unknown
  - type: markdown
    content: "{{ state_attr('sensor.onebusaway_40_55778_situations', 'markdown_content') }}"
    text_only: true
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
