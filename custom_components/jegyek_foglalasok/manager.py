"""Listens to the mails of the IMAP integration and keeps the list of bookings."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any
import uuid

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .book import CANCELLED, BookingBook
from .const import CONF_IMAP_ENTRIES, CONF_OWN_ADDRESSES, CONF_SHOW_CODES, DOMAIN, EVENT_BOOKING, EVENT_IMAP
from .parser import calendar_parts, html_parts, is_interesting, parse_mail
from .structured import decode_part

_LOGGER = logging.getLogger(__name__)
RETRY = (2, 10, 30, None)  # seconds


class BookingManager:
    """One instance per Home Assistant."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.show_codes: bool = entry.options.get(CONF_SHOW_CODES, False)
        self._accounts: list[str] = entry.options.get(CONF_IMAP_ENTRIES) or []
        # forwarded mails are only accepted from these: anybody could write "From: airline" into one
        accounts = [hass.config_entries.async_get_entry(a) for a in self._accounts]
        self._own: list[str] = [*(entry.options.get(CONF_OWN_ADDRESSES) or []), *(a.data.get("username") or "" for a in accounts if a)]
        self._store: Store[dict[str, Any]] = Store(hass, 1, DOMAIN)
        self._listeners: list = []
        self.book = BookingBook()
        self.items: list[dict[str, Any]] = []

    async def async_start(self) -> None:
        data = await self._store.async_load() or {}
        self.book = BookingBook(data.get("items"), data.get("removed"))
        self.refresh()
        self.entry.async_on_unload(self.hass.bus.async_listen(EVENT_IMAP, self.async_handle_mail))
        self.entry.async_on_unload(async_track_time_interval(self.hass, self._tick, timedelta(minutes=5)))

    @callback
    def async_add_listener(self, listener) -> Any:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _tick(self, _now: datetime) -> None:
        before = self.items
        self.refresh(notify=False)
        if self.items != before:
            self._notify()

    @callback
    def refresh(self, notify: bool = True) -> None:
        now = dt_util.now()
        self.book.prune(now)
        self.items = self.book.listing(now, self.show_codes)
        if notify:
            self._notify()

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(lambda: {"items": self.book.items, "removed": self.book.removed}, 2)
        self.refresh()

    async def async_handle_mail(self, event: Event) -> None:
        data = event.data
        if data.get("entry_id") not in self._accounts:
            return
        sender, subject, parts = data.get("sender") or "", data.get("subject") or "", data.get("parts") or {}
        if not is_interesting(sender, subject, parts):
            return
        custom = data.get("custom")
        text = custom if isinstance(custom, str) and custom.strip() else data.get("text") or ""
        calendars = [c for part in calendar_parts(parts) if (c := await self._fetch(data, part))]
        pages = [p for part in html_parts(parts) if (p := await self._fetch(data, part))]
        self.async_process(sender, subject, text, _when(data.get("date")), calendars, "".join(pages))

    async def _fetch(self, data: dict[str, Any], part: str) -> str:
        """An attachment or the HTML version, through the IMAP integration."""
        if not self.hass.services.has_service("imap", "fetch_part") or not data.get("uid"):
            return ""
        request = {"entry": data["entry_id"], "uid": data["uid"], "part": part}
        for wait in RETRY:
            try:
                answer = await self.hass.services.async_call("imap", "fetch_part", request, blocking=True, return_response=True)
                break
            except HomeAssistantError as err:
                # the first mail comes before the mailbox is fully set up, and it cannot be asked until then
                _LOGGER.debug("Part %s of a mail could not be fetched: %s", part, err)
                if wait is None:
                    return ""
                await asyncio.sleep(wait)
        return decode_part(answer.get("part_data") or "", answer.get("content_transfer_encoding"))

    @callback
    def async_process(self, sender: str, subject: str, text: str, when: datetime, calendars: list[str], page: str = "") -> None:
        news = []
        for update in parse_mail(sender, subject, text, when, calendars, page, self._own):
            _LOGGER.debug("Booking in a mail: %s", update["tipus"])
            if result := self.book.apply(update, when):
                news.append(result)
        self._changed()
        # a mail read again after a restart, or an old one, is not news
        if dt_util.now() - when > timedelta(hours=12):
            return
        for what, item in news:
            self._fire(what, item)

    @callback
    def _fire(self, what: str, item: dict[str, Any]) -> None:
        shown = next((i for i in self.items if i["id"] == item["id"]), None)
        if shown is None:
            if what != CANCELLED:
                return
            shown = {k: v for k, v in item.items() if k != "kod"}
        self.hass.bus.async_fire(EVENT_BOOKING, shown | {"tortent": what})

    @callback
    def async_add(self, item: dict[str, Any]) -> str:
        """By hand, from the calendar or the action."""
        key = f"kezi-{uuid.uuid4().hex[:12]}"
        self.book.items[key] = {k: v for k, v in item.items() if v not in ("", None)} | {
            "id": key, "kezi": True, "frissitve": dt_util.now().isoformat()
        }
        self._changed()
        return key

    @callback
    def async_update(self, key: str, item: dict[str, Any]) -> bool:
        if key not in self.book.items:
            return False
        self.book.items[key].update(item)
        self._changed()
        return True

    @callback
    def async_remove(self, key: str) -> bool:
        done = self.book.remove(key)
        if done:
            self._changed()
        return done


def _when(value: Any) -> datetime:
    """Local time of the mail (the event has a datetime, or a string if it was fired by hand)."""
    if isinstance(value, str):
        value = dt_util.parse_datetime(value)
    if not isinstance(value, datetime):
        return dt_util.now()
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt_util.UTC)
    return dt_util.as_local(value)
