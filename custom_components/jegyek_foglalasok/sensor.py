"""Number of bookings with the list, and the next one."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import BookingEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(
        [
            BookingCount(entry.runtime_data, entry, "bookings", "mdi:ticket-confirmation"),
            NextBooking(entry.runtime_data, entry, "next", "mdi:calendar-star"),
        ]
    )


class BookingCount(BookingEntity, SensorEntity):
    _attr_native_unit_of_measurement = "db"

    @property
    def native_value(self) -> int:
        return len(self.manager.items)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"foglalasok": self.manager.items}


class NextBooking(BookingEntity, SensorEntity):
    """Start of the next booking (the running ones do not count)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def _next(self) -> dict[str, Any] | None:
        return next((i for i in self.manager.items if not i["folyamatban"]), None)

    @property
    def native_value(self) -> datetime | None:
        return datetime.fromisoformat(self._next["kezd"]) if self._next else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        item = self._next or {}
        return {k: item[k] for k in ("id", "cim", "tipus", "hely", "ulohely", "kod", "honnan", "hova") if k in item}
