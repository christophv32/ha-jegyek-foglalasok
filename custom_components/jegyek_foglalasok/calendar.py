"""The bookings as a calendar. New ones can be added by hand on the calendar page."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEntityFeature, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .book import DEFAULT_LENGTH
from .entity import BookingEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([BookingCalendar(entry.runtime_data, entry, "calendar", "mdi:ticket-confirmation-outline")])


class BookingCalendar(BookingEntity, CalendarEntity):
    _attr_supported_features = (
        CalendarEntityFeature.CREATE_EVENT | CalendarEntityFeature.DELETE_EVENT | CalendarEntityFeature.UPDATE_EVENT
    )

    @property
    def _events(self) -> list[CalendarEvent]:
        return sorted((_event(i) for i in self.manager.items), key=lambda e: e.start_datetime_local)

    @property
    def event(self) -> CalendarEvent | None:
        """The current or next one."""
        return self._events[0] if self.manager.items else None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        return [e for e in self._events if e.start_datetime_local < end_date and e.end_datetime_local > start_date]

    async def async_create_event(self, **kwargs: Any) -> None:
        self.manager.async_add(_item(kwargs) | {"tipus": "egyeb"})

    async def async_update_event(
        self, uid: str, event: dict[str, Any], recurrence_id: str | None = None, recurrence_range: str | None = None
    ) -> None:
        if not self.manager.async_update(uid, _item(event)):
            raise ServiceValidationError("Ez a foglalás már nincs meg.")

    async def async_delete_event(self, uid: str, recurrence_id: str | None = None, recurrence_range: str | None = None) -> None:
        if not self.manager.async_remove(uid):
            raise ServiceValidationError("Ez a foglalás már nincs meg.")


def _event(item: dict[str, Any]) -> CalendarEvent:
    start = dt_util.as_local(datetime.fromisoformat(item["kezd"]))
    end = dt_util.as_local(datetime.fromisoformat(item["vege"])) if item.get("vege") else None
    names = (("Járat", "jarat"), ("Kapu", "kapu"), ("Hely", "ulohely"), ("Foglalási kód", "kod"), ("Szolgáltató", "szolgaltato"))
    details = [f"{name}: {item[key]}" for name, key in names if item.get(key)]
    if item.get("megjegyzes"):
        details.append(item["megjegyzes"])
    first: date | datetime = start
    last: date | datetime = end or start + DEFAULT_LENGTH
    if item.get("egesz_nap"):
        first = start.date()
        last = max((end or start).date(), first + timedelta(days=1))
    return CalendarEvent(
        start=first, end=last, summary=item["cim"], location=item.get("hely"), description="\n".join(details) or None, uid=item["id"]
    )


def _item(event: dict[str, Any]) -> dict[str, Any]:
    if "rrule" in event and event["rrule"]:
        raise ServiceValidationError("Ismétlődő eseményt ide nem lehet felvenni.")
    start, end = event["dtstart"], event["dtend"]
    all_day = not isinstance(start, datetime)
    return {
        "cim": event["summary"],
        "kezd": (dt_util.start_of_local_day(start) if all_day else dt_util.as_local(start)).isoformat(),
        "vege": (dt_util.start_of_local_day(end) if all_day else dt_util.as_local(end)).isoformat(),
        "egesz_nap": all_day,
        "hely": event.get("location") or "",
        "megjegyzes": event.get("description") or "",
    }
