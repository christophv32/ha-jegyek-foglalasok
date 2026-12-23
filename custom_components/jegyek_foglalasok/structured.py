"""Machine readable data in mails: calendar attachments and schema.org reservations.

No Home Assistant imports, only the standard library.
"""
from __future__ import annotations

import base64
import binascii
from datetime import date, datetime, time, timedelta, tzinfo
import html
from html.parser import HTMLParser
import json
import quopri
import re
from typing import Any
from zoneinfo import ZoneInfo

VOID = {"meta", "link", "img", "br", "hr", "input", "area", "base", "col", "embed", "source", "track", "wbr"}
# invitations of calendar programs are meetings, not bookings
_MEETING = re.compile(r"Google Calendar|Microsoft Exchange|Microsoft Corporation//Outlook|Zoom|Apple Inc", re.I)


def decode_part(data: str, encoding: str | None) -> str:
    """Text of a mail part as the IMAP integration returns it (transfer encoded)."""
    encoding = (encoding or "").strip().lower()
    try:
        if encoding == "base64":
            raw = base64.b64decode(data)
        elif encoding == "quoted-printable":
            raw = quopri.decodestring(data.encode("utf-8", "surrogateescape"))
        else:
            raw = data.encode("utf-8", "surrogateescape")
    except (binascii.Error, ValueError):
        return ""
    for charset in ("utf-8", "cp1250"):
        try:
            return raw.decode(charset)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


# --- calendar files -------------------------------------------------------------------


def _unescape(value: str) -> str:
    return re.sub(r"\\([\\;,nN])", lambda m: "\n" if m[1] in "nN" else m[1], value).strip()


def _ics_time(params: str, value: str, zone: tzinfo) -> tuple[datetime | None, bool]:
    """(time, all day)"""
    match = re.match(r"(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})\d{0,2}(Z?))?$", value.strip())
    if not match:
        return None, False
    if named := re.search(r"TZID=\"?([^;:\"]+)", params):
        try:
            zone = ZoneInfo(named[1])
        except (KeyError, ValueError, OSError):
            pass  # a private zone name: take it as local time
    try:
        day = date(int(match[1]), int(match[2]), int(match[3]))
        if match[4] is None:
            return datetime.combine(day, time(), zone), True
        if match[6]:
            zone = ZoneInfo("UTC")
        return datetime.combine(day, time(int(match[4]), int(match[5])), zone), False
    except ValueError:
        return None, False


def parse_ics(text: str, zone: tzinfo) -> list[dict[str, Any]]:
    """Events of a calendar file. ``zone`` is for the times without one."""
    lines = re.sub(r"\r?\n[ \t]", "", text).splitlines()
    head = "\n".join(lines[:12])
    if _MEETING.search(head):
        return []
    cancelled = bool(re.search(r"^METHOD:CANCEL", text, re.M | re.I))
    out: list[dict[str, Any]] = []
    event: dict[str, tuple[str, str]] | None = None
    nested = 0
    for line in lines:
        # the name can have quoted parameters with a colon in them
        if not (match := re.match(r'((?:[^":]|"[^"]*")*):(.*)$', line)):
            continue
        name, value = match[1], match[2]
        key, _, params = name.partition(";")
        key = key.upper()
        if key == "BEGIN":
            if value.upper() == "VEVENT":
                event, nested = {}, 0
            elif event is not None:
                nested += 1
        elif key == "END":
            if value.upper() == "VEVENT" and event is not None:
                if item := _ics_item(event, cancelled, zone):
                    out.append(item)
                event = None
            elif event is not None:
                nested -= 1
        elif event is not None and not nested:
            event.setdefault(key, (params, value))
    return out


def _ics_item(event: dict[str, tuple[str, str]], cancelled: bool, zone: tzinfo) -> dict[str, Any] | None:
    get = lambda key: _unescape(event.get(key, ("", ""))[1])  # noqa: E731
    start, all_day = _ics_time(*event.get("DTSTART", ("", "")), zone)
    if start is None:
        return None
    end, _ = _ics_time(*event.get("DTEND", ("", "")), zone)
    start = start.astimezone(zone)
    organizer = re.search(r'CN=(?:"([^"]+)"|([^;:"]+))', event.get("ORGANIZER", ("", ""))[0])
    item: dict[str, Any] = {
        "uid": get("UID"),
        # some put the time into the title as well
        "cim": re.sub(r"[\s,–-]*\d{4}\. ?\d{1,2}\. ?\d{1,2}\.? ?\d{1,2}:\d{2}$", "", get("SUMMARY")) or "Foglalás",
        "kezd": start,
        "vege": end.astimezone(zone) if end and end > start else None,
        "egesz_nap": all_day,
        "hely": re.sub(r"\s+", " ", get("LOCATION")).strip(" ."),
        "szolgaltato": _unescape(organizer[1] or organizer[2]) if organizer else "",
    }
    if cancelled or get("STATUS").upper() == "CANCELLED":
        item["torolt"] = True
    return item


# --- schema.org -----------------------------------------------------------------------


class _Microdata(HTMLParser):
    """Collects itemscope / itemprop trees and JSON-LD scripts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, Any]] = []
        self.scripts: list[str] = []
        self._open: list[tuple[str, dict | None, tuple[dict, str] | None]] = []
        self._scopes: list[dict] = []
        self._text: list[str] = []
        self._script: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag == "script":
            self._script = [] if "ld+json" in a.get("type", "") else None
            return
        prop, scope, wants_text = a.get("itemprop"), None, None
        parent = self._scopes[-1] if self._scopes else None
        if "itemscope" in a:
            scope = {"@type": a.get("itemtype", "").rstrip("/").rsplit("/", 1)[-1]}
            if prop and parent is not None:
                parent.setdefault(prop, scope)
            else:
                self.items.append(scope)
        elif prop and parent is not None:
            value = a.get("content") or a.get("datetime") or (a.get("href") or a.get("src") if tag in ("a", "link", "img") else "")
            if value or tag in VOID:
                parent.setdefault(prop, value)
            else:
                wants_text, self._text = (parent, prop), []
        if tag not in VOID:
            self._open.append((tag, scope, wants_text))
            if scope is not None:
                self._scopes.append(scope)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            if self._script is not None:
                self.scripts.append("".join(self._script))
            self._script = None
            return
        if not any(t == tag for t, _, _ in self._open):
            return
        while self._open:
            name, scope, wants_text = self._open.pop()
            if scope is not None:
                self._scopes.pop()
            if wants_text:
                wants_text[0].setdefault(wants_text[1], " ".join("".join(self._text).split()))
            if name == tag:
                break

    def handle_data(self, data: str) -> None:
        (self._text if self._script is None else self._script).append(data)


def _walk(node: Any) -> list[dict[str, Any]]:
    if isinstance(node, list):
        return [x for n in node for x in _walk(n)]
    if not isinstance(node, dict):
        return []
    kind = node.get("@type")
    kind = kind[0] if isinstance(kind, list) and kind else kind
    if isinstance(kind, str) and kind.rsplit("/", 1)[-1].endswith("Reservation"):
        return [node | {"@type": kind.rsplit("/", 1)[-1]}]
    return [x for key in ("@graph", "mainEntity", "subReservation") for x in _walk(node.get(key))]


def parse_schema(page: str, zone: tzinfo) -> list[dict[str, Any]]:
    """Reservations that the sender marked up for mail programs."""
    if "schema.org" not in page:
        return []
    parser = _Microdata()
    try:
        parser.feed(page)
        parser.close()
    except (AssertionError, ValueError):
        pass
    nodes = _walk(parser.items)
    for script in parser.scripts:
        try:
            nodes += _walk(json.loads(script.strip().removeprefix("<!--").removesuffix("-->")))
        except ValueError:
            continue
    return [item for node in nodes if (item := _reservation(node, zone))]


def _str(node: Any, *path: str) -> str:
    for key in path:
        if isinstance(node, list):
            node = node[0] if node else None
        node = node.get(key) if isinstance(node, dict) else None
    if isinstance(node, list):
        node = node[0] if node else ""
    if isinstance(node, dict):
        node = node.get("name", "")
    return html.unescape(str(node)).strip() if node not in (None, "") else ""


def _iso(value: str, zone: tzinfo) -> tuple[datetime | None, bool]:
    if not value:
        return None, False
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return datetime.combine(date.fromisoformat(value), time(), zone), True
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None, False
    return moment if moment.tzinfo else moment.replace(tzinfo=zone), False


def _address(node: Any) -> str:
    if isinstance(node, list):
        node = node[0] if node else None
    if isinstance(node, str):
        return node.strip()
    if not isinstance(node, dict):
        return ""
    return ", ".join(x for x in (_str(node, "postalCode"), _str(node, "addressLocality"), _str(node, "streetAddress")) if x)


def _reservation(node: dict[str, Any], zone: tzinfo) -> dict[str, Any] | None:
    from .airports import AIRPORT_ZONE  # noqa: PLC0415

    kind, what = node["@type"], node.get("reservationFor")
    what = what[0] if isinstance(what, list) and what else what
    what = what if isinstance(what, dict) else {}
    out: dict[str, Any] = {
        "kod": _str(node, "reservationNumber") or _str(node, "reservationId"),
        "szolgaltato": _str(node, "provider") or _str(node, "bookingAgent"),
        "egesz_nap": False,
        "vege": None,
    }
    if "cancel" in _str(node, "reservationStatus").lower():
        out["torolt"] = True
    seat = _str(node, "airplaneSeat") or _str(node, "reservedTicket", "ticketedSeat", "seatNumber")
    if seat:
        out["ulohely"] = seat
    if kind == "FlightReservation":
        origin, target = _str(what, "departureAirport", "iataCode"), _str(what, "arrivalAirport", "iataCode")
        number = _str(what, "flightNumber")
        carrier = _str(what, "airline", "iataCode")
        out |= {
            "tipus": "repulo",
            "jarat": (number if number.upper().startswith(carrier.upper()) else f"{carrier}{number}").replace(" ", "").upper(),
            "honnan": origin, "hova": target,
            "honnan_nev": _str(what, "departureAirport"), "hova_nev": _str(what, "arrivalAirport"),
            "szolgaltato": _str(what, "airline") or out["szolgaltato"],
            "kapu": _str(what, "departureGate"), "terminal": _str(what, "departureTerminal"),
        }
        out["kezd"], _ = _iso(_str(what, "departureTime"), ZoneInfo(AIRPORT_ZONE[origin]) if origin in AIRPORT_ZONE else zone)
        out["vege"], _ = _iso(_str(what, "arrivalTime"), ZoneInfo(AIRPORT_ZONE[target]) if target in AIRPORT_ZONE else zone)
        return out if out["jarat"] else None
    if kind in ("TrainReservation", "BusReservation", "BoatReservation"):
        stop = {"TrainReservation": "Station", "BusReservation": "BusStop", "BoatReservation": "BoatTerminal"}[kind]
        out |= {
            "tipus": {"TrainReservation": "vonat", "BusReservation": "busz", "BoatReservation": "hajo"}[kind],
            "jarat": _str(what, "trainNumber") or _str(what, "busNumber"),
            "honnan_nev": _str(what, f"departure{stop}"), "hova_nev": _str(what, f"arrival{stop}"),
        }
        out["cim"] = " – ".join(x for x in (out["honnan_nev"], out["hova_nev"]) if x) or _str(what, "name")
        out["kezd"], _ = _iso(_str(what, "departureTime"), zone)
        out["vege"], _ = _iso(_str(what, "arrivalTime"), zone)
    elif kind == "LodgingReservation":
        out |= {"tipus": "szallas", "cim": _str(what, "name"), "hely": _address(what.get("address"))}
        out["kezd"], out["egesz_nap"] = _iso(_str(node, "checkinTime") or _str(node, "checkinDate"), zone)
        out["vege"], _ = _iso(_str(node, "checkoutTime") or _str(node, "checkoutDate"), zone)
    elif kind == "RentalCarReservation":
        out |= {"tipus": "auto", "cim": _str(what, "name") or "Autóbérlés", "hely": _str(node, "pickupLocation") or _address(node.get("pickupLocation"))}
        out["kezd"], _ = _iso(_str(node, "pickupTime"), zone)
        out["vege"], _ = _iso(_str(node, "dropoffTime"), zone)
    else:
        place = what.get("location") if isinstance(what.get("location"), dict) else what
        out |= {
            "tipus": {"EventReservation": "esemeny", "FoodEstablishmentReservation": "etterem"}.get(kind, "idopont"),
            "cim": _str(what, "name"),
            "hely": ", ".join(x for x in (_str(place, "name") if place is not what else "", _address(place.get("address"))) if x),
        }
        out["kezd"], out["egesz_nap"] = _iso(_str(what, "startDate") or _str(node, "startTime"), zone)
        out["vege"], _ = _iso(_str(what, "endDate") or _str(node, "endTime"), zone)
    if out["kezd"] is None or not out.get("cim"):
        return None
    if out["vege"] and out["vege"] <= out["kezd"]:
        out["vege"] = out["kezd"] + timedelta(hours=1)
    return out
