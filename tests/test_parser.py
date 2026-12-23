"""Recognition and merging, without Home Assistant."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.jegyek_foglalasok.book import CANCELLED, CHANGED, NEW, BookingBook
from custom_components.jegyek_foglalasok.parser import calendar_parts, find_time, is_interesting, parse_mail
from custom_components.jegyek_foglalasok.structured import decode_part, parse_ics

from .mails import MAILS

TZ = ZoneInfo("Europe/Budapest")
NOW = datetime(2027, 1, 15, 8, 0, tzinfo=TZ)


def parse(name, when=NOW):
    sender, subject, text, calendars, page = MAILS[name]
    return parse_mail(sender, subject, text, when, calendars, page)


def one(name):
    (item,) = parse(name)
    return {k: v.isoformat()[:16] if k in ("kezd", "vege") else v for k, v in item.items() if k != "id"}


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("vet_new", {"tipus": "idopont", "cim": "Oltás", "kezd": "2027-01-18T18:00", "vege": "2027-01-18T18:20",
                     "hely": "Minta utca 1, 1111 Budapest", "szolgaltato": "Minta Rendelő: Kisállat"}),
        ("theatre", {"tipus": "esemeny", "cim": "MINTA DARAB", "kezd": "2027-02-05T19:00", "vege": "2027-02-05T21:00", "szolgaltato": "Jegy.hu",
                     "hely": "Minta Színház, 1111 Budapest, Minta tér 3", "ulohely": "Földszint Közép 7. sor 13., 14. szék", "kod": "12345678"}),
        ("concert_old", {"tipus": "esemeny", "cim": "MINTA ZENEKAR", "kezd": "2027-05-26T20:00", "hely": "Minta Aréna", "ulohely": "E kapu (2 db)", "szolgaltato": "Jegy.hu"}),
        ("boarding", {"tipus": "repulo", "cim": "Budapest → Zurich", "jarat": "LX1234", "honnan": "BUD", "hova": "ZRH", "honnan_nev": "Budapest", "hova_nev": "Zurich",
                      "kezd": "2027-01-20T09:45", "vege": "2027-01-20T11:25", "ulohely": "17E", "terminal": "2A", "beszallas": "09:20", "csoport": "4",
                      "kod": "ABC123", "checkin": True, "szolgaltato": "MINTA AIR"}),
        ("train", {"tipus": "vonat", "cim": "Roma Termini – Fiumicino Aeroporto", "honnan_nev": "Roma Termini", "hova_nev": "Fiumicino Aeroporto",
                   "jarat": "Leonardo express", "kezd": "2027-02-14T05:20", "vege": "2027-02-14T05:52", "kod": "1234567890", "szolgaltato": "Trenitalia"}),
        ("hotel", {"tipus": "szallas", "cim": "Minta Hotel & Spa", "hely": "9999, Mintaváros, Fő utca 5.", "kezd": "2027-02-10T14:00", "vege": "2027-02-13T10:00", "kod": "9988776655"}),
        ("clinic", {"tipus": "idopont", "cim": "Szemészet - vizsgálat", "kezd": "2027-01-19T12:00", "vege": "2027-01-19T12:30",
                    "hely": "Minta Klinika, 1111 Budapest, Minta út 1", "kod": "M00000001.1"}),
        ("course", {"tipus": "idopont", "cim": "Haladó Tanfolyam", "kezd": "2027-01-25T18:00", "jovahagyasra_var": True}),
        ("museum", {"tipus": "esemeny", "cim": "MINTA Tickets", "kezd": "2027-01-22T19:00", "kod": "20270118-44"}),
    ],
)
def test_recognised(name, expected):
    assert one(name) == expected


@pytest.mark.parametrize("name", ["pass", "meeting", "past", "newsletter", "shop"])
def test_ignored(name):
    assert parse(name) == []


def test_flight_times_are_local():
    (trip,) = parse("checkin_back")
    assert trip["kezd"].isoformat() == "2027-01-28T21:45:00-05:00"
    assert trip["vege"].isoformat() == "2027-01-29T14:30:00+01:00"  # lands on the next day


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2027. augusztus 30. 19 óra", "2027-08-30T19:00"), ("Saturday, June 6, 2027 17:00", "2027-06-06T17:00"), ("2027. okt. 2., szombat, 9:30", "2027-10-02T09:30"),
        ("25 April 2027 at 13:45", "2027-04-25T13:45"), ("04/22/27 7:00 PM", "2027-04-22T19:00"), ("2027-03-01 08:05", "2027-03-01T08:05"),
    ],
)
def test_dates(text, expected):
    assert find_time(f"x {text} y", TZ)[0].isoformat()[:16] == expected


def test_all_day_and_dst():
    (event,) = parse_ics("BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART;VALUE=DATE:20270701\nDTEND;VALUE=DATE:20270704\nSUMMARY:Tábor\nEND:VEVENT\nEND:VCALENDAR", TZ)
    assert event["egesz_nap"] and (event["vege"] - event["kezd"]).days == 3


def test_decode_part():
    assert decode_part("w6FydsOteg==", "base64") == "árvíz"
    assert decode_part("=C3=A1rv=C3=ADz", "quoted-printable") == "árvíz"
    assert decode_part("árvíz", "8bit") == "árvíz"


def test_parts():
    parts = {"0": {"content_type": "text/plain"}, "1": {"content_type": "application/octet-stream", "filename": "Foglalas.ICS"}, "2": {"content_type": "text/calendar"}}
    assert calendar_parts(parts) == ["1", "2"]
    assert is_interesting("x@example.com", "Szia", parts) and not is_interesting("x@example.com", "Szia", {})


def test_forwarded():
    sender, subject, text, _, _ = MAILS["concert_old"]
    body = f"---------- Forwarded message --------- Feladó: Jegy.hu <{sender}> Date: 2027. jan. 5., K, 7:00 Subject: {subject} To: <en@example.com> {text}"
    own = ["En@example.com"]
    assert parse_mail("en@example.com", f"Fwd: {subject}", body, NOW, own=own) == parse("concert_old")
    assert parse_mail("Minta <en@example.com>", f"Fwd: {subject}", body, NOW, own=own) == parse("concert_old")
    for stranger in ("idegen@example.com", "en@example.com <idegen@example.com>", '"<en@example.com>" <idegen@example.com>', ""):
        assert parse_mail(stranger, f"Fwd: {subject}", body, NOW, own=own) == []
    assert parse_mail("en@example.com", f"Fwd: {subject}", body, NOW) == []


def run(*names):
    book, news = BookingBook(), []
    for n, name in enumerate(names):
        when = NOW + timedelta(minutes=n)
        news += [r[0] for u in parse(name, when) if (r := book.apply(u, when))]
    return book, news


def test_moved_and_cancelled():
    book, news = run("vet_new", "vet_moved")
    assert news == [NEW, CHANGED]
    (item,) = book.listing(NOW)
    assert item["kezd"].startswith("2027-01-18T17:50") and item["hely"]
    book, news = run("vet_new", "vet_moved", "vet_cancelled", "vet_new")
    assert news == [NEW, CHANGED, CANCELLED] and book.listing(NOW) == []


def test_reminder_is_not_news():
    book, news = run("theatre", "theatre_reminder")
    assert news == [NEW]
    (item,) = book.listing(NOW)
    assert "Minta tér 3" in item["hely"] and "kod" not in item
    assert book.listing(NOW, codes=True)[0]["kod"] == "12345678"


def test_journey():
    """The check-in mail is replaced by the flights, two boarding passes share a ticket, the gate comes last."""
    book, news = run("checkin", "boarding", "boarding2", "checkin", "gate")
    (item,) = book.listing(NOW)
    assert item["jarat"] == "LX1234" and item["ulohely"] == "17E; 17F" and item["kapu"] == "F11"
    assert item["cim"] == "Budapest → Zurich"
    assert news == [NEW, NEW, CHANGED]


def test_gate_of_an_unknown_flight():
    assert run("gate")[0].items == {}


def test_order_and_end():
    book, _ = run("theatre", "hotel", "vet_new")
    assert [i["tipus"] for i in book.listing(NOW)] == ["idopont", "esemeny", "szallas"]
    book.prune(datetime(2027, 2, 6, tzinfo=TZ))
    assert len(book.items) == 1
    assert book.listing(datetime(2027, 2, 11, tzinfo=TZ))[0]["folyamatban"] is True


def test_removed_stays_away():
    book, _ = run("theatre")
    (key,) = book.items
    assert book.remove(key) and not book.remove(key)
    assert book.apply(parse("theatre")[0], NOW + timedelta(hours=1)) is None and book.items == {}


def flights(name):
    return [(i["jarat"], i["honnan"], i["hova"], f"{i['kezd']:%m%d %H:%M}", f"{i['vege']:%m%d %H:%M}", i.get("terminal"), i.get("ulohely")) for i in parse(name)]


def test_wizzair():
    assert flights("wizz") == [
        ("W61234", "BUD", "MXP", "0119 06:00", "0119 07:45", "2B", None), ("W61235", "MXP", "BUD", "0122 22:50", "0123 00:35", "1", None),
    ]
    assert flights("wizz_seats")[0][-1] == "12A; 12B" and flights("wizz_seats")[1][-1] is None
    assert flights("wizz_en") == [("W64321", "BUD", "TGM", "0204 08:30", "0204 10:30", "2B", None)]
    assert all(i["kod"] == "QWE12X" for n in ("wizz", "wizz_en", "wizz_checkin", "wizz_delay") for i in parse(n))
    assert not any("Minta" in str(i) for i in parse("wizz"))
    assert parse("wizz_ad") == []


def test_ryanair():
    assert flights("ryanair") == [
        ("FR1234", "BUD", "NUE", "0208 06:50", "0208 08:15", None, None), ("FR1235", "NUE", "BUD", "0211 16:45", "0211 18:05", None, None),
    ]


def test_wizzair_checkin():
    book, news = run("wizz", "wizz_checkin")
    assert news == [NEW, NEW] and [i.get("checkin_nyitva") for i in book.listing(NOW)] == [True, None]
    book, news = run("wizz_checkin", "wizz")  # the booking came later
    assert [i.get("jarat") for i in book.listing(NOW)] == ["W61234", "W61235"]


@pytest.mark.parametrize(("name", "start"), [("wizz_delay", "2027-01-22T23:40"), ("wizz_delay_midnight", "2027-01-23T00:20")])
def test_wizzair_delay(name, start):
    book, news = run("wizz", name)
    assert news == [NEW, NEW, CHANGED]
    assert [i["kezd"][:16] for i in book.listing(NOW)] == ["2027-01-19T06:00", start]


def stays(book):
    return [(i["cim"], i["kezd"][:16], i["vege"][:16], i.get("hely")) for i in book.listing(NOW)]


def test_booking():
    book, news = run("booking")
    assert stays(book) == [("Minta Residences", "2027-02-28T14:00", "2027-03-02T11:00", "Minta utca 2, Mintaváros, 22408, Szerbia")]
    book, news = run("booking", "booking_moved", "booking_reminder")
    assert news == [NEW, CHANGED]
    assert stays(book) == [("Minta Residences", "2027-03-01T14:00", "2027-03-03T11:00", "Minta utca 2, Mintaváros, 22408, Szerbia")]
    assert "1111" not in str(book.items)  # the PIN is not kept
    assert stays(run("booking_reminder")[0])[0][0] == "Minta Residences"
    assert parse("booking_ad") == []


def test_booking_cancelled():
    book, news = run("booking_en")
    assert stays(book) == [("Minta Chic", "2027-04-30T14:00", "2027-05-02T11:00", "28 Minta, Novi Sad, 21000, Serbia")]
    book, news = run("booking_en", "booking_cancelled")
    assert news == [NEW, CANCELLED] and book.items == {}


def test_airbnb():
    book, news = run("airbnb", "airbnb_reminder")
    assert news == [NEW]
    assert stays(book) == [("Minta, Stanza doppia", "2027-07-11T13:00", "2027-07-14T10:00", "Via Minta, 4, 00185 Roma RM, Italy")]
    book, news = run("airbnb", "airbnb_reminder", "airbnb_cancelled")
    assert news == [NEW, CANCELLED] and book.items == {}
    assert parse("airbnb_request") == []
    # no year in the mail: at the end of December it is the next one
    (item,) = parse("airbnb_old", datetime(2026, 12, 20, tzinfo=TZ))
    assert item["cim"] == "2-Minta & Peace Central Szeged" and item["kezd"].year == item["vege"].year == 2027
