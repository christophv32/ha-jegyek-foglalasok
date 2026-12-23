"""The list of bookings: merges the updates and forgets the past ones."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

NEW, CHANGED, CANCELLED = "uj", "modositva", "torolve"
_TIMES = ("kezd", "vege")
_WATCHED = ("kezd", "vege", "hely", "kapu", "terminal")
DEFAULT_LENGTH = timedelta(hours=2)


class BookingBook:
    """Bookings by id. ``items`` and ``removed`` are plain JSON data, ready to be stored."""

    def __init__(self, items: dict[str, dict[str, Any]] | None = None, removed: dict[str, str] | None = None) -> None:
        self.items = items or {}
        self.removed = removed or {}  # taken off by the user: an old mail must not bring it back

    def apply(self, update: dict[str, Any], when: datetime) -> tuple[str, dict[str, Any]] | None:
        """Merge an update. Returns what happened, and the booking, if it is news."""
        update = {k: v.isoformat() if k in _TIMES and isinstance(v, datetime) else v for k, v in update.items()}
        only_known = update.pop("csak_frissit", False)
        cancelled = update.pop("torolt", False)
        key, stamp = update["id"], when.isoformat()
        if key not in self.items and update.get("cim"):
            # the reminder can come without the id that the first mail had
            key = next((k for k, i in self.items.items() if i.get("cim") == update["cim"] and i["kezd"] == update["kezd"]), key)
            update["id"] = key
        if key not in self.items and update.get("jarat") and update.get("kod"):
            # delayed past midnight: the same flight, but on another day
            key = next((k for k, i in self.items.items() if i.get("jarat") == update["jarat"] and i.get("kod") == update["kod"] and _near(i, update)), key)
            update["id"] = key
        if key not in self.items and update.get("tipus") == "szallas":
            key = next((k for k, i in self.items.items() if _same_stay(i, update)), key)
            update["id"] = key
        old = self.items.get(key)
        if old and update.get("tipus") == "szallas" and not cancelled and not old.get("cim", "").endswith(update["cim"]):
            del update["cim"]  # not every mail has the exact name
        if old and stamp < old["frissitve"]:
            for name, value in update.items():
                old.setdefault(name, value)
            return None
        if cancelled:
            self.removed[key] = update.get("vege") or update["kezd"]
            return (CANCELLED, self.items.pop(key)) if old else None
        if old is None:
            if only_known or key in self.removed or self._covered(update):
                return None
            if _end(update) < when:
                return None
            self._drop_itinerary(update)
            self.items[key] = update | {"frissitve": stamp}
            return NEW, self.items[key]
        before = {k: old.get(k) for k in _WATCHED}
        if update.get("ulohely") and old.get("tipus") == "repulo":
            from .parser import join_seats  # noqa: PLC0415

            update["ulohely"] = join_seats(old.get("ulohely", ""), update["ulohely"])
        if only_known:
            update = {k: v for k, v in update.items() if k not in ("kezd", "cim")}
        if update.get("hely") and update["hely"] in old.get("hely", ""):
            del update["hely"]  # the old one is more detailed
        elif old.get("hely") and old["hely"] in update.get("hely", ""):
            before["hely"] = update["hely"]  # only more detailed: not news
        old.update(update)
        old["frissitve"] = stamp
        # a gate or a hall that has just become known is news as well
        return (CHANGED, old) if any(old.get(k) != v for k, v in before.items() if old.get(k)) else None

    def _covered(self, update: dict[str, Any]) -> bool:
        """The check-in mail is about the whole journey: not needed if its flights are known."""
        if not update.get("utvonal"):
            return False
        legs = [i for i in self.items.values() if i.get("kod") == update.get("kod") and i.get("jarat")]
        for leg in legs:
            if _time(leg["kezd"]) == _time(update["kezd"]) or (leg.get("honnan") == update.get("honnan") and _near(leg, update)):
                if update.get("checkin_nyitva") and not leg.get("checkin"):
                    leg["checkin_nyitva"] = True
                return True
        return False

    def _drop_itinerary(self, update: dict[str, Any]) -> None:
        if not update.get("jarat") or not update.get("kod"):
            return
        for key, item in list(self.items.items()):
            if item.get("utvonal") and item.get("kod") == update["kod"] and _time(item["kezd"]) <= _time(update["kezd"]) <= _end(item):
                del self.items[key]

    def remove(self, key: str) -> bool:
        item = self.items.pop(key, None)
        if item is None:
            return False
        self.removed[key] = item.get("vege") or item["kezd"]
        return True

    def prune(self, now: datetime) -> None:
        for key, item in list(self.items.items()):
            if _end(item) < now:
                del self.items[key]
        for key, until in list(self.removed.items()):
            if _time(until) < now - timedelta(days=2):
                del self.removed[key]

    def listing(self, now: datetime, codes: bool = False) -> list[dict[str, Any]]:
        """What to show, the next one first."""
        out = []
        for item in self.items.values():
            if _end(item) < now:
                continue
            shown = {k: v for k, v in item.items() if k != "kod" or codes}
            shown["folyamatban"] = _time(item["kezd"]) <= now
            out.append(shown)
        out.sort(key=lambda i: _time(i["kezd"]))
        return out


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _same_stay(one: dict[str, Any], other: dict[str, Any]) -> bool:
    if one.get("tipus") != "szallas" or one.get("szolgaltato") != other.get("szolgaltato"):
        return False
    if one.get("kod") and one.get("kod") == other.get("kod"):
        return True
    names = one.get("cim", ""), other.get("cim", "")
    return one["kezd"][:10] == other["kezd"][:10] and (names[0].endswith(names[1]) or names[1].endswith(names[0]))


def _near(one: dict[str, Any], other: dict[str, Any]) -> bool:
    return abs(_time(one["kezd"]) - _time(other["kezd"])) < timedelta(hours=18)


def _end(item: dict[str, Any]) -> datetime:
    """When it is over."""
    start = item["kezd"] if isinstance(item["kezd"], datetime) else _time(item["kezd"])
    if item.get("vege"):
        end = item["vege"] if isinstance(item["vege"], datetime) else _time(item["vege"])
        return max(end, start)
    return start + (timedelta(days=1) if item.get("egesz_nap") else DEFAULT_LENGTH)
