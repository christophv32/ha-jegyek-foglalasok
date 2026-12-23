"""Recognise bookings and tickets in mails (no Home Assistant imports, so it is easy to test).

``parse_mail`` puts together what the calendar attachment, the schema.org data and the
text of one mail say. Every item has ``cim`` and ``kezd``, and an ``id`` that is the same
in the next mail about it.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta, tzinfo
import html
import re
from typing import Any
import unicodedata
from zoneinfo import ZoneInfo

from .airports import AIRPORT_ZONE
from .structured import parse_ics, parse_schema

TYPES = ("repulo", "vonat", "busz", "hajo", "szallas", "esemeny", "etterem", "idopont", "auto", "egyeb")

_ADDRESS = r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
_FORWARDED = re.compile(r"^\s*(?:(?:fwd?|fw|továbbítva|továbbítás|továbbítom|tov|vs|tr|wg)\s*:\s*)+", re.I)
_ORIGINAL_SENDER = re.compile(r"\b(?:feladó|from|küldő|von)\s*:[^@]{0,120}?(" + _ADDRESS + ")", re.I)

# worth a closer look (the attachments are only fetched for these)
INTERESTING = re.compile(
    r"foglal|időpont|jegy|belép|regisztráció|beszáll|utazás|szállás|járat|rendezvény|esemény|emlékeztető"
    r"|book|reserv|ticket|appointment|itinerary|boarding|check.?in|flight|gate|trip|hotel|confirm|purchase|event|megrendelés|vásárlás",
    re.I,
)

_MONTHS = {
    **dict(zip("január február március április május június július augusztus szeptember október november december".split(), range(1, 13))),
    **dict(zip("jan feb mar apr may jun jul aug sep oct nov dec".split(), range(1, 13))),
    **dict(zip("january february march april may june july august september october november december".split(), range(1, 13))),
    "febr": 2, "márc": 3, "ápr": 4, "máj": 5, "jún": 6, "júl": 7, "szept": 9, "okt": 10, "sept": 9,
}
_M = "|".join(sorted(_MONTHS, key=len, reverse=True))
_HOUR = r"(?P<h>[01]?\d|2[0-3])[:.](?P<mi>[0-5]\d)(?::\d\d)?\s?(?P<ap>[AP]M)?"
_GAP = r"[\s,]*(?:\(?(?:hétfő|kedd|szerda|csütörtök|péntek|szombat|vasárnap|mon|tue|wed|thu|fri|sat|sun)[a-z]*\)?)?[\s,]*(?:at|from|kor|-)?\s*"
_DATES = (
    r"(?P<y>20\d\d)[.\-/]\s?(?P<m>\d{1,2})[.\-/]\s?(?P<d>\d{1,2})\.?",
    rf"(?P<y>20\d\d)\.?\s(?P<mn>{_M})\.?\s(?P<d>\d{{1,2}})\.?",
    rf"(?P<mn>{_M})\.?\s(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s(?P<y>20\d\d)",
    rf"(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\.?\s(?P<mn>{_M})\.?,?\s(?P<y>20\d\d)",
    r"(?P<d>\d{1,2})[./](?P<m>\d{1,2})[./](?P<y>20\d\d)",
    r"(?P<m>\d{1,2})/(?P<d>\d{1,2})/(?P<y2>\d\d)",
)
_DATE_TIMES = tuple(re.compile(d + _GAP + rf"(?:{_HOUR}|(?P<ho>[01]?\d|2[0-3]) óra)", re.I) for d in _DATES)
_CONFIRMED = re.compile(
    r"sikeres|rögzítettük|visszaigazol|jóváhagyásra|módosítottuk|emlékeztet|foglalásod|köszönjük,? hogy|időpontot foglalt"
    r"|confirm|thank you for your|your (?:booking|reservation|appointment|tickets?)|successful|reminder",
    re.I,
)
_SUBJECT = re.compile(
    r"foglal|időpont|visszaigazol|regisztráció|jegyed|jegyeid|megvásárolt|emlékeztető|book(?:ing|ed)|reservation|appointment|confirm|your .*tickets?|registration",
    re.I,
)
_NOT_A_BOOKING = re.compile(r"hírlevél|newsletter|incorrect|^re:|kérdőív|survey|értékel|review|verif|csomag|parcel|kiszállítás|delivery|számla|invoice|jelszó|password", re.I)
_CANCELLED = re.compile(r"törl|lemond|cancel", re.I)
_LABEL = (r"(?:időpont|helyszín|telephely|cím|orvos|szolgáltatás|program|vizsgálattípus|esemény|előadóhely|előadás dátuma|id[őõ]|dátum|date|time"
          r"|location|address|venue|where|when|jegyek|mobiljegyek|köszönjük|szeretettel|ügyszám|foglalás)")


def is_forwarded(subject: str) -> bool:
    return bool(_FORWARDED.match(subject or ""))


def is_own(sender: str, own: Iterable[str]) -> bool:
    address = re.search(rf"<({_ADDRESS})>\s*$", sender or "") or re.fullmatch(rf"\s*({_ADDRESS})\s*", sender or "")
    return bool(address) and address[1].lower() in {o.strip().lower() for o in own}


def unwrap(sender: str, subject: str, text: str) -> tuple[str, str, str]:
    """Original sender, subject and text of a mail that the user forwarded from another mailbox."""
    if not (prefix := _FORWARDED.match(subject or "")):
        return sender, subject, text
    plain = html.unescape(text or "")
    subject = subject[prefix.end():]
    if not (match := _ORIGINAL_SENDER.search(plain[:4000])):
        return sender, subject, text
    rest = plain[match.end():]
    at = rest[:600].find(subject.strip()) if subject.strip() else -1
    return match[1], subject, rest[at + len(subject.strip()):] if at >= 0 else rest


def clean_text(text: str) -> str:
    """Plain text on one line, from plain text, HTML or Markdown-like mail bodies."""
    text = re.sub(r"(?is)<(style|script|head)\b.*?</\1>", " ", text or "")
    text = html.unescape(re.sub(rf"(?s)<(?!{_ADDRESS}>)[^>]+>", " ", text))
    text = re.sub(r"\]\(\S*?\)", " ", text)
    text = re.sub(r"[\u200b-\u200f\u034f\u00ad\ufeff]", "", text)
    return re.sub(r"[\s|*#\[\]]+", " ", text).strip()


def slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60]


def _first(pattern: str, text: str, flags: int = re.I) -> str:
    match = re.search(pattern, text, flags)
    return match[1].strip(" .,:;-–|") if match else ""


def _moment(match: re.Match[str], zone: tzinfo) -> datetime | None:
    g = match.groupdict()
    month = int(g["m"]) if g.get("m") else _MONTHS.get((g.get("mn") or "").lower(), 0)
    hour = int(g.get("h") or g.get("ho") or 0)
    if ap := (g.get("ap") or "").upper():
        hour = hour % 12 + (12 if ap == "PM" else 0)
    try:
        return datetime(int(g.get("y") or 2000 + int(g["y2"])), month, int(g["d"]), hour, int(g.get("mi") or 0), tzinfo=zone)
    except ValueError:
        return None


def find_time(text: str, zone: tzinfo) -> tuple[datetime, datetime | None, re.Match[str]] | None:
    """First date with a time in the text: (start, end or None, match)."""
    found = []
    for pattern in _DATE_TIMES:
        for match in pattern.finditer(text):
            if moment := _moment(match, zone):
                found.append((match.start(), moment, match))
                break
    if not found:
        return None
    _, start, match = min(found, key=lambda f: f[0])
    end = None
    if until := re.match(r"\s*(?:-|–|—|to)\s*([01]?\d|2[0-3]):([0-5]\d)\b", text[match.end():]):
        end = start.replace(hour=int(until[1]), minute=int(until[2]))
        if end <= start:
            end = None
    return start, end, match


def _airport_zone(code: str, zone: tzinfo) -> tzinfo:
    return ZoneInfo(AIRPORT_ZONE[code]) if code in AIRPORT_ZONE else zone


def _clock(day: datetime, clock: str, zone: tzinfo) -> datetime:
    hour, minute = (int(x) for x in clock.split(":"))
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone)


def _arrival(start: datetime, clock: str, zone: tzinfo) -> datetime:
    end = _clock(start, clock, zone)
    while end <= start:  # lands on the next day
        end += timedelta(days=1)
    return end


# --- senders with a rule of their own -------------------------------------------------


def _lufthansa_group(subject: str, text: str, when: datetime) -> list[dict[str, Any]]:
    zone = when.tzinfo
    if subject.startswith("Boarding pass"):
        leg = re.search(
            r"\b(\d{2}[A-Z]{3}\d{2}) ([A-Z0-9]{2}) ?(\d{1,4})\b(?: operated by .{2,40}?)? ([A-Z]{3}) ([A-Z]{3}) .{2,80}?(\d{2}:\d{2}) (\d{2}:\d{2})",
            text,
        )
        if not leg:
            return []
        origin, target = leg[4], leg[5]
        try:
            day = datetime(2000 + int(leg[1][5:]), _MONTHS[leg[1][2:5].lower()], int(leg[1][:2]))
        except (KeyError, ValueError):
            return []
        start = _clock(day, leg[6], _airport_zone(origin, zone))
        return [{
            "tipus": "repulo", "jarat": f"{leg[2]}{int(leg[3])}", "honnan": origin, "hova": target, "kezd": start,
            "vege": _arrival(start, leg[7], _airport_zone(target, zone)),
            "ulohely": _first(r"\bSeat (\d{1,2}[A-K])\b", text, 0), "kapu": _first(r"\bGate ([A-Z]?\d{1,3}[A-Z]?)\b", text, 0),
            "terminal": _first(r"\bTerminal ([A-Z0-9]{1,3})\b", text, 0), "beszallas": _first(r"\bBoarding (\d{2}:\d{2})", text, 0),
            "csoport": _first(r"\bBoarding Group (?:GROUP )?(\w{1,3})\b", text, 0), "kod": _first(r"\bBooking code:? ([A-Z0-9]{6})\b", text, 0),
            "checkin": True,
        }]
    if gate := re.match(r"Departure from gate (\S+)", subject):
        flight = _first(r"\bYour flight ([A-Z0-9]{2} ?\d{1,4}) from", text, 0).replace(" ", "")
        found = find_time(text[:900], zone)
        if flight and found:
            return [{"tipus": "repulo", "jarat": flight, "kezd": found[0], "kapu": gate[1], "csak_frissit": True}]
        return []
    if re.search(r"check.?in", subject, re.I) and "hand baggage" not in subject and "carry-on" not in subject:
        trip = re.search(r"Travel details (\d{2})\.(\d{2})\.(\d{4}) .{0,30}?\b([A-Z]{3}) ([A-Z]{3}) .{2,80}?(\d{2}:\d{2}) (\d{2}:\d{2})", text)
        code = _first(r"\bBooking code:? ([A-Z0-9]{6})\b", text, 0)
        if not trip or not code:
            return []
        start = _clock(datetime(int(trip[3]), int(trip[2]), int(trip[1])), trip[6], _airport_zone(trip[4], zone))
        return [{
            "id": f"ut-{code}-{trip[4]}-{start:%Y%m%d}", "tipus": "repulo", "utvonal": True, "honnan": trip[4], "hova": trip[5],
            "kezd": start, "vege": _arrival(start, trip[7], _airport_zone(trip[5], zone)), "kod": code, "checkin_nyitva": True,
        }]
    return []


def _jegyhu(subject: str, text: str, when: datetime) -> list[dict[str, Any]]:
    out = []
    pattern = r"(?:részletei|szolgáltatási díj|kényelmi díj)\s+(?P<t>.{2,120}?)\s*Előadóhely:\s*(?P<v>.{2,120}?)\s*(?:térkép\s*)?Előadás dátuma:\s*"
    for match in re.finditer(pattern, text):
        found = find_time(text[match.end():match.end() + 60], when.tzinfo)
        if not found:
            continue
        rest = text[match.end():]
        stop = re.search(r"A megvásárolt|Előadóhely:|Ossza meg|Összesen", rest)
        seats = [
            s.strip(" -") for s in re.findall(r"(?:Mobiljegyek|Jegyek adatai:|díj)\s+(.{2,80}?)\s+-?\s*\d[\d ]* Ft", rest[: stop.start() if stop else 1500])
        ]
        out.append({
            "tipus": "esemeny", "cim": match["t"], "hely": match["v"], "kezd": found[0], "szolgaltato": "Jegy.hu",
            "ulohely": _seats(seats), "kod": _first(r"Vásárlás azonosító:\s*(\d{5,12})", text),
        })
    return out


def _seats(seats: list[str]) -> str:
    """``Földszint 7. sor 13., 14. szék``: the same row only once."""
    rows: dict[str, list[str]] = {}
    for seat in seats:
        match = re.match(r"(.*?\bsor)\s+(\d+)\. szék$", seat)
        rows.setdefault(match[1] if match else seat, []).append(match[2] if match else "")
    out = []
    for row, numbers in rows.items():
        if numbers[0]:
            out.append(f"{row} {', '.join(n + '.' for n in numbers)} szék")
        else:
            out.append(row + (f" ({len(numbers)} db)" if len(numbers) > 1 else ""))
    return "; ".join(out)


def _trenitalia(subject: str, text: str, when: datetime) -> list[dict[str, Any]]:
    rome = ZoneInfo("Europe/Rome")
    match = re.search(r"([A-Z][\w .]{2,40}?) of (\d{2})/(\d{2})/(\d{4}) (.{2,50}?) \((\d{2}:\d{2})\) - (.{2,50}?) \((\d{2}:\d{2})\)", text)
    if not match:
        return []
    start = _clock(datetime(int(match[4]), int(match[3]), int(match[2])), match[6], rome)
    train = re.sub(r".*(?:Trenitalia|confirmation) ", "", match[1])
    return [{
        "tipus": "vonat", "cim": f"{match[5]} – {match[7]}", "honnan_nev": match[5], "hova_nev": match[7], "jarat": train, "kezd": start,
        "vege": _arrival(start, match[8], rome), "kod": _first(r"Ticket Code (\d{6,14})", text), "szolgaltato": "Trenitalia",
    }]


_DAY = r"(20\d\d\. ?\d\d?\. ?\d\d?\.|20\d\d-\d\d-\d\d|\d\d/\d\d/20\d\d)"
_WIZZ_LEG = re.compile(
    r"(?:(?:Járat száma|Flight Number)\s*:\s*([A-Z0-9]{2}) ?(\d{1,4})\s+)?"
    r"(?:Indulási hely|Departs from)\s*:\s*(?:Érkezési hely|Arrives to)\s*:\s*"
    r"(.{2,70}?) \(([A-Z]{3})\) (.{2,70}?) \(([A-Z]{3})\) "
    + _DAY + r"[ T](\d{1,2}:\d\d)(?::\d\d)? " + _DAY + r"[ T](\d{1,2}:\d\d)"
)
_WIZZ_DELAY = re.compile(
    r"\b([A-Z]{3}) ([A-Z]{3}) .{4,120}?(\d{1,2}:\d\d) ([A-Z0-9]{2}) ?(\d{1,4}) (\d{1,2}:\d\d) (\d\d)/(\d\d)/(20\d\d) \d\d/\d\d/20\d\d"
)


def _wizzair(subject: str, text: str, when: datetime) -> list[dict[str, Any]]:
    zone = when.tzinfo
    code = _first(r"(?:visszaigazoló kódja|Visszaigazoló kód|onfirmation code|Reservation code)\s*:\s*([A-Z0-9]{6})\b", text, 0) or _first(
        r"\b([A-Z0-9]{6})$", subject, 0
    )
    if delay := _WIZZ_DELAY.search(text) if re.search(r"\b(?:delayed|késik|Updated travel information)\b", text) else None:
        origin, target = delay[1], delay[2]
        # 12/01/2027 can be read in two ways, but this mail comes right before the flight
        days = []
        for month, day in ((7, 8), (8, 7)):
            try:
                days.append(_clock(datetime(int(delay[9]), int(delay[month]), int(delay[day])), delay[3], _airport_zone(origin, zone)))
            except ValueError:
                continue
        if not days:
            return []
        start = min(days, key=lambda d: abs(d - when))
        return [{
            "tipus": "repulo", "jarat": f"{delay[4]}{int(delay[5])}", "honnan": origin, "hova": target, "kezd": start,
            "vege": _arrival(start, delay[6], _airport_zone(target, zone)), "kod": code,
        }]
    out = []
    for leg in _WIZZ_LEG.finditer(text):
        origin, target = leg[4], leg[6]
        numbers = [int(n) for n in re.findall(r"\d+", leg[7])]
        year, month, day = numbers if numbers[0] > 31 else reversed(numbers)
        try:
            start = _clock(datetime(year, month, day), leg[8], _airport_zone(origin, zone))
        except ValueError:
            continue
        item = {
            "tipus": "repulo", "honnan": origin, "hova": target, "kezd": start,
            "vege": _arrival(start, leg[10], _airport_zone(target, zone)), "kod": code,
            "terminal": _first(r"\b(?:Terminal )?(\d[A-Z]?)(?:-[a-z]+)?(?: terminál)?$", leg[3], 0) if "ermin" in leg[3] else "",
        }
        if leg[1]:
            seats = re.findall(rf"\b{origin}-{target} (?:(?![A-Z]{{3}}-[A-Z]{{3}}).){{0,60}}?\b(\d{{1,2}}[A-F])\b", text[:leg.start()])
            out.append(item | {"jarat": f"{leg[1]}{int(leg[2])}", "ulohely": "; ".join(dict.fromkeys(seats))})
        elif code:  # the check-in mail has no flight number
            out.append(item | {"id": f"ut-{code}-{origin}-{start:%Y%m%d}", "utvonal": True, "kozvetlen": True, "checkin_nyitva": True})
    return out


_RYANAIR_LEG = re.compile(
    r"\b([A-Z0-9]{2}) ?(\d{1,4}) [^\d]{2,50}? - [^\d]{2,50}? (\d\d)/(\d\d)/(20\d\d) "
    r"[^\d]{3,30}?(\d{1,2}:\d\d) [^\d]{3,30}?(\d{1,2}:\d\d) \(([A-Z]{3})\) ?- ?\(([A-Z]{3})\)"
)


def _ryanair(subject: str, text: str, when: datetime) -> list[dict[str, Any]]:
    code = _first(r"(?:Foglalási szám|Reservation(?: number)?|Booking (?:reference|number))\s*:?\s*([A-Z0-9]{6})\b", text, 0)
    out = []
    for leg in _RYANAIR_LEG.finditer(text):
        origin, target = leg[8], leg[9]
        try:
            start = _clock(datetime(int(leg[5]), int(leg[4]), int(leg[3])), leg[6], _airport_zone(origin, when.tzinfo))
        except ValueError:
            continue
        out.append({
            "tipus": "repulo", "jarat": f"{leg[1]}{int(leg[2])}", "honnan": origin, "hova": target, "kezd": start,
            "vege": _arrival(start, leg[7], _airport_zone(target, when.tzinfo)), "kod": code,
        })
    return out


_DAYS_ONLY = tuple(re.compile(d, re.I) for d in _DATES[:5])
_HOURS = re.compile(r"[^\d]{0,14}(\d{1,2}:\d\d) ?([AP]M)?(?:[^\d]{1,10}(\d{1,2}:\d\d) ?([AP]M)?)?", re.I)


def _hour(start: datetime, clock: str, half: str | None) -> datetime:
    hour, minute = (int(x) for x in clock.split(":"))
    if half:
        hour = hour % 12 + (12 if half.upper() == "PM" else 0)
    return start.replace(hour=hour, minute=minute)


def _booking(subject: str, text: str, when: datetime) -> list[dict[str, Any]]:
    code = _first(r"(?:visszaigazolás száma|visszaigazolási szám|confirmation(?: number)?|booking number)\s*:?\s*(\d{8,12})\b", text)
    days = []
    for label, latest in ((r"(?:Bejelentkezés|Check-in)\s*:?\s", False), (r"(?:Kijelentkezés|Check-out)\s*:?\s", True)):
        day = None
        for at in re.finditer(label, text):
            near = text[at.end():at.end() + 34]
            if found := next((m for m in (p.search(near) for p in _DAYS_ONLY) if m), None):
                day = _moment(found, when.tzinfo)
                hours = _HOURS.match(text[at.end() + found.end():])
                if day and hours:
                    day = _hour(day, hours[3], hours[4]) if latest and hours[3] else _hour(day, hours[1], hours[2])
                break
        days.append(day)
    if not code or not all(days):  # the advertisements have dates too, but no number
        return []
    name = (
        _first(r"(?:confirmed at|cancell?ed (?:for|at)) (.{2,90})$", subject)
        or _first(r"(?:Köszönjük!|az Ön) (.{2,90}?)(?:-(?:beli|i|ban|ben))? foglalás", subject)
        or _first(r"Készen áll (.{2,90}?) szálláshelyére", text)
    )
    return [{
        "id": f"booking-{code}", "tipus": "szallas", "cim": name or "Booking.com szállás", "kezd": days[0], "vege": days[1], "kod": code,
        "hely": _first(r"(?:Elhelyezkedés|Location) (.{5,120}?) (?:Telefon|Phone)\b", text, 0), "szolgaltato": "Booking.com",
        "torolt": bool(re.search(r"cancell?ed|lemond|töröl|törlés", subject, re.I) or re.search(r"\b(?:has been|successfully) cancell?ed", text[:600])),
    }]


_MD = rf"(?:(?P<d>\d{{1,2}})\.? (?P<mn>{_M})\b\.?|(?P<mn2>{_M})\.? (?P<d2>\d{{1,2}})\b\.?)"
_AIRBNB_STAY = re.compile(
    rf"(?:Check-in|Bejelentkezés) (?:[^\d ]{{2,10}},? )?{_MD}(?P<h1>.{{0,24}}?) (?:Check-?out|Kijelentkezés) (?:[^\d ]{{2,10}},? )?"
    + _MD.replace("<d", "<e").replace("<mn", "<en") + r"(?P<h2>.{0,16})", re.I
)
_AIRBNB_CANCELLED = re.compile(
    rf"Reservation cancell?ed (?P<t>(?:(?!Reservation cancell?ed).){{3,90}}?) (?:(?P<d>\d{{1,2}})(?: (?P<mn>{_M}))? ?[–-] ?\d{{1,2}} (?P<mnx>{_M})|(?P<mn2>{_M}) (?P<d2>\d{{1,2}}) ?[–-])\b", re.I
)


def _next_day(day: str, month: str, after: datetime) -> datetime | None:
    """These mails have no year in them."""
    for year in (after.year, after.year + 1):
        try:
            found = datetime(year, _MONTHS[month.lower()], int(day), tzinfo=after.tzinfo)
        except (KeyError, ValueError):
            continue
        if found > after - timedelta(days=3):
            return found
    return None


def _airbnb(subject: str, text: str, when: datetime) -> list[dict[str, Any]]:
    if re.match(r"re:", subject, re.I):  # messages of the host
        return []
    if re.search(r"cancell?ed", subject, re.I):
        gone = _AIRBNB_CANCELLED.search(text)
        start = _next_day(gone["d"] or gone["d2"], gone["mn"] or gone["mnx"] or gone["mn2"], when) if gone else None
        if not start:
            return []
        return [{"id": f"airbnb-{slug(gone['t'])}-{start:%Y%m%d}", "tipus": "szallas", "cim": gone["t"], "kezd": start, "szolgaltato": "Airbnb", "torolt": True}]
    stay = _AIRBNB_STAY.search(text)
    if not stay or not re.search(r"confirmed|reminder|all set|almost time|visszaigazol|megerősít|emlékeztet", f"{subject} {text[:300]}", re.I):
        return []
    start = _next_day(stay["d"] or stay["d2"], stay["mn"] or stay["mn2"], when)
    end = _next_day(stay["e"] or stay["e2"], stay["en"] or stay["en2"], start) if start else None
    if not start or not end:
        return []
    if hours := _HOURS.match(stay["h1"]):
        start = _hour(start, hours[1], hours[2])
    if hours := _HOURS.match(stay["h2"]):
        end = _hour(end, hours[1], hours[2])
    title = _first(
        r"(?:.*\ball set for |.*\btrip to [^.]{2,60}\. )(.{3,140}?) (?:Entire|Private|Shared|Hotel|Room)\b[\w /-]{0,25}? ?hosted by", text[:stay.start()]
    )
    # "all set for Rome <name>": the town is in the subject, or the sentence is there twice
    town = _first(r"confirmed for (.{2,50})$", subject) or _first(r"all set for (.{2,50}?) You.{1,2}re all set for \1 ", text)
    if town and title.startswith(town + " "):
        title = title[len(town) + 1:]
    title = title or "Airbnb szállás"
    return [{
        "id": f"airbnb-{slug(title)}-{start:%Y%m%d}", "tipus": "szallas", "cim": title, "kezd": start, "vege": end, "szolgaltato": "Airbnb",
        "hely": _first(r"\b(?:Address|Cím) (.{5,110}?)(?: (?:Get directions|View|Show|Guests|Útvonal|Vendégek)\b|$)", text[stay.start("h2"):], 0),
        "kod": _first(r"\b(?:Reservation|Confirmation) code:? ([A-Z0-9]{8,12})\b", text, 0),
    }]


_RULES = (
    (("swiss.com", "lufthansa.com", "austrian.com", "brusselsairlines.com"), _lufthansa_group),
    (("interticket.com", "interticket.hu", "jegy.hu"), _jegyhu),
    (("trenitalia.it", "trenitalia.com"), _trenitalia),
    (("wizzair.com",), _wizzair),
    (("ryanair.com",), _ryanair),
    (("booking.com",), _booking),
    (("airbnb.com", "airbnb.hu"), _airbnb),
)


# public transport: passes and tickets that say nothing about a trip
_SKIP = ("mavcsoport.hu", "mav.hu", "volanbusz.hu", "bkk.hu")


def _domain(sender: str) -> str:
    return (sender or "").rsplit("@", 1)[-1].strip(" >").lower()


def _is_from(domain: str, domains: tuple[str, ...]) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in domains)


def _rule(sender: str):
    domain = _domain(sender)
    return next((r for domains, r in _RULES if _is_from(domain, domains)), None)


def _generic(sender: str, subject: str, text: str, when: datetime) -> list[dict[str, Any]]:
    """A confirmation that has a date with a time in it."""
    if not _SUBJECT.search(subject) or _NOT_A_BOOKING.search(subject) or not _CONFIRMED.search(f"{subject} {text[:1500]}"):
        return []
    found = find_time(text[:4000], when.tzinfo)
    if not found or found[0] < when:
        return []
    start, end, match = found
    title = _first(rf"(?:vizsgálattípus|szolgáltatás|program|esemény)\s*:?\s+(?!részlet)(.{{3,90}}?)\s*(?:{_LABEL}\b\s*:|$)", text[:4000])
    if not title or title.lower().startswith(("időpont", "foglal")):
        title = re.sub(
            r"(?i)\b(?:sikeres(?:en)?|új|a|az|your|new|foglalás(?:od|a|i)?|időpontfoglalás|visszaigazolása?|visszaigazolás|jóváhagy\w* vár"
            r"|booking|reservation|confirmation|confirmed|regisztráció|módosítása|emlékeztető)\b", " ", subject)
        title = re.sub(r"(?i)\s+(?:are|is) here\b.*|\s*\bid:? [\w-]+$", "", title)
        title = re.sub(r"\s*\[.*?\]|\s+", " ", title).strip(" -–:,!.|") or subject
    place = _first(rf"(?:helyszín|előadóhely|telephely|location|venue)\s*:\s*(.{{3,100}}?)\s*(?:{_LABEL}\b|$)", text[:4000])
    address = _first(rf"(?:\bcím|\baddress)\s*:\s*(.{{5,100}}?)\s*(?:{_LABEL}\b|$)", text[:4000])
    return [{
        "tipus": _kind(f"{sender} {subject} {title}"), "cim": title[:120], "kezd": start, "vege": end,
        "hely": ", ".join(x for x in (place, address) if x),
        "kod": _first(r"(?:booking (?:code|number|reference)|confirmation (?:id|number|code)|foglalási (?:szám|kód|azonosító)|ügyszám)\s*:?\s*([A-Z0-9][A-Z0-9.-]{4,24})", text),
        "jovahagyasra_var": bool(re.search(r"jóváhagyásra vár|awaiting (?:approval|confirmation)", text, re.I)),
    }]


def _kind(text: str) -> str:
    for kind, pattern in (
        ("repulo", r"repül|flight|airline"),
        ("szallas", r"szállás|hotel|apartman|airbnb|hostel|vendégház|booking\.com"),
        ("etterem", r"asztalfoglal|étterem|restaurant|table for"),
        ("esemeny", r"színház|koncert|concert|mozi|cinema|fesztivál|festival|előadás|jegy|ticket|múzeum|museum|kiállítás"),
        ("busz", r"\bbusz|flixbus"),
    ):
        if re.search(pattern, text, re.I):
            return kind
    return "idopont"


# --- putting it together --------------------------------------------------------------


def _key(item: dict[str, Any]) -> str:
    if item.get("id"):
        return item["id"]
    if item["tipus"] == "repulo" and item.get("jarat"):
        return f"{item['jarat']}-{item['kezd']:%Y%m%d}"
    if uid := item.get("uid"):
        return f"ics-{slug(uid)}"
    return f"{slug(item['cim'])}-{item['kezd']:%Y%m%d%H%M}"


def is_interesting(sender: str, subject: str, parts: dict[str, dict[str, Any]]) -> bool:
    if _is_from(_domain(sender), _SKIP):
        return False
    return bool(_rule(sender) or INTERESTING.search(subject or "") or calendar_parts(parts))


def calendar_parts(parts: dict[str, dict[str, Any]]) -> list[str]:
    return [
        k for k, p in (parts or {}).items()
        if p.get("content_type") in ("text/calendar", "application/ics") or str(p.get("filename", "")).lower().endswith(".ics")
    ][:5]


def html_parts(parts: dict[str, dict[str, Any]]) -> list[str]:
    return [k for k, p in (parts or {}).items() if p.get("content_type") == "text/html"][:1]


def parse_mail(
    sender: str, subject: str, text: str, when: datetime, calendars: list[str] | None = None, page: str = "", own: Iterable[str] = ()
) -> list[dict[str, Any]]:
    """Bookings in one mail. ``when`` is the local time of the mail, ``own`` the addresses that may forward."""
    zone = when.tzinfo
    if is_forwarded(subject) and not is_own(sender, own):
        return []
    sender, subject, text = unwrap(sender, subject, text)
    if _is_from(_domain(sender), _SKIP):
        return []
    subject, text = clean_text(subject), clean_text(text)
    items = [item for calendar in calendars or [] for item in parse_ics(calendar, zone)]
    for item in items:
        item["tipus"] = _kind(f"{sender} {subject} {item['cim']} {item['szolgaltato']}")
    items += parse_schema(page, zone)
    rule = _rule(sender)
    texts = rule(subject, text, when) if rule else [] if items else _generic(sender, subject, text, when)
    if any(more["tipus"] == "szallas" for more in texts):
        items = [item for item in items if item["tipus"] != "szallas"]  # the text of these has more
    for more in texts:
        for item in items:
            same_flight = item.get("jarat") and item.get("jarat") == more.get("jarat")
            if same_flight or (item.get("kezd") and item["kezd"] == more["kezd"]):
                for key, value in more.items():
                    if value and not item.get(key):
                        item[key] = value
                if more.get("hely") and more["hely"] not in item["hely"]:
                    item["hely"] = f"{more['hely']}, {item['hely']}"  # the name of the place, then its address
                if rule and more["tipus"] != "idopont":
                    item["tipus"] = more["tipus"]
                break
        else:
            items.append(more)
    out: dict[str, dict[str, Any]] = {}
    for item in items:
        if not item.get("kezd"):
            continue
        if item["tipus"] == "repulo" and not item.get("cim"):
            item["cim"] = " → ".join(x for x in (item.get("honnan_nev") or item.get("honnan"), item.get("hova_nev") or item.get("hova")) if x) or item.get("jarat", "Repülőút")
        item["id"] = _key(item)
        item.pop("uid", None)
        if item["id"] in out:  # several tickets for the same event: collect the seats
            item["ulohely"] = join_seats(out[item["id"]].get("ulohely", ""), item.get("ulohely", ""))
        out[item["id"]] = {k: v for k, v in item.items() if v not in ("", None, False)}
    return list(out.values())


def join_seats(old: str, new: str) -> str:
    """Two people on the same flight get a mail each."""
    have = [s.strip() for s in old.split(";") if s.strip()]
    return "; ".join(have + [s for s in (x.strip() for x in new.split(";")) if s and s not in have])
