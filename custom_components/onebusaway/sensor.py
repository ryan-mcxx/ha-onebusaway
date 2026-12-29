"""Sensor platform for OneBusAway."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import ATTRIBUTION, CONF_STOP_ID, DOMAIN
from .coordinator import Arrival, OneBusAwayConfigEntry, OneBusAwayCoordinator
from .markdown import situations_to_markdown

PARALLEL_UPDATES = 0

ARRIVAL_TYPE_ICONS = {"predicted": "mdi:rss", "scheduled": "mdi:timetable"}
NO_ARRIVAL_ICON = "mdi:train-bus"


@dataclass(frozen=True, kw_only=True)
class OneBusAwaySensorDescription(SensorEntityDescription):
    """Describes a OneBusAway sensor."""

    value_fn: Callable[[OneBusAwayCoordinator], datetime | str | int | None]
    attributes_fn: Callable[[OneBusAwayCoordinator], dict[str, Any]] | None = None
    icon_fn: Callable[[OneBusAwayCoordinator], str] | None = None


def _arrival(coordinator: OneBusAwayCoordinator, index: int) -> Arrival | None:
    arrivals = coordinator.data.arrivals
    return arrivals[index] if index < len(arrivals) else None


def _arrival_attributes(
    coordinator: OneBusAwayCoordinator, index: int
) -> dict[str, Any]:
    if not (arrival := _arrival(coordinator, index)):
        return {}
    attributes = asdict(arrival)
    del attributes["arrival_time"]  # This is the sensor state.
    attributes["route_name"] = attributes.pop("route")
    return attributes


def _arrival_icon(coordinator: OneBusAwayCoordinator, index: int) -> str:
    # The icon is read even while unavailable, when there may be no data yet.
    if coordinator.data and (arrival := _arrival(coordinator, index)):
        return ARRIVAL_TYPE_ICONS[arrival.arrival_type]
    return NO_ARRIVAL_ICON


def _arrival_descriptions(
    prefix: str, index: int
) -> tuple[OneBusAwaySensorDescription, ...]:
    def value(attribute: str) -> Callable[[OneBusAwayCoordinator], Any]:
        return lambda c: getattr(_arrival(c, index), attribute, None)

    return (
        OneBusAwaySensorDescription(
            key=f"{prefix}_arrival",
            translation_key=f"{prefix}_arrival",
            device_class=SensorDeviceClass.TIMESTAMP,
            value_fn=value("arrival_time"),
            attributes_fn=lambda c: _arrival_attributes(c, index),
            icon_fn=lambda c: _arrival_icon(c, index),
        ),
        OneBusAwaySensorDescription(
            key=f"{prefix}_arrival_route",
            translation_key=f"{prefix}_arrival_route",
            value_fn=value("route"),
        ),
        OneBusAwaySensorDescription(
            key=f"{prefix}_arrival_destination",
            translation_key=f"{prefix}_arrival_destination",
            value_fn=value("headsign"),
        ),
    )


SENSOR_DESCRIPTIONS: tuple[OneBusAwaySensorDescription, ...] = (
    *_arrival_descriptions("next", 0),
    *_arrival_descriptions("second", 1),
    *_arrival_descriptions("third", 2),
    OneBusAwaySensorDescription(
        key="situations",
        translation_key="situations",
        value_fn=lambda c: len(c.data.situations),
        attributes_fn=lambda c: (
            {"markdown_content": situations_to_markdown(c.data.situations)}
            if c.data.situations
            else {}
        ),
    ),
    OneBusAwaySensorDescription(
        key="next_refresh",
        translation_key="next_refresh",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: c.next_refresh,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OneBusAwayConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up OneBusAway sensors."""
    for subentry_id, coordinator in entry.runtime_data.items():
        async_add_entities(
            (
                OneBusAwaySensor(
                    coordinator, entry.subentries[subentry_id], description
                )
                for description in SENSOR_DESCRIPTIONS
            ),
            config_subentry_id=subentry_id,
        )


class OneBusAwaySensor(CoordinatorEntity[OneBusAwayCoordinator], SensorEntity):
    """A sensor for one OneBusAway stop."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    # These change on nearly every poll and would bloat the database.
    _unrecorded_attributes = frozenset(
        {
            "markdown_content",
            "distance_from_stop_meters",
            "last_update",
            "vehicle_latitude",
            "vehicle_longitude",
        }
    )
    entity_description: OneBusAwaySensorDescription

    def __init__(
        self,
        coordinator: OneBusAwayCoordinator,
        subentry: ConfigSubentry,
        description: OneBusAwaySensorDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        unique_id = subentry.unique_id or subentry.subentry_id
        self._attr_unique_id = f"{unique_id}-{description.key}"
        # Prefix every entity ID so one recorder glob can match them all.
        self.entity_id = (
            f"sensor.{DOMAIN}_{slugify(subentry.data[CONF_STOP_ID])}_{description.key}"
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, unique_id)},
            name=subentry.title,
            manufacturer="OneBusAway",
            model="Stop",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> datetime | str | int | None:
        """Return the state of the sensor."""
        return self.entity_description.value_fn(self.coordinator)

    @property
    def icon(self) -> str | None:
        """Return a data dependent icon, or None to use icons.json."""
        if icon_fn := self.entity_description.icon_fn:
            return icon_fn(self.coordinator)
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra details."""
        if attributes_fn := self.entity_description.attributes_fn:
            return attributes_fn(self.coordinator)
        return None
