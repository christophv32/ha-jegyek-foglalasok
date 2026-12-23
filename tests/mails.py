"""Made-up mails in the senders' wording: (sender, subject, text, calendars, html). No real person or booking."""
NAME = "Kedves Minta Mária!"


def ics(summary, start, end, uid="", method="REQUEST", extra="", prodid="-//Minta//HU"):
    lines = ["BEGIN:VCALENDAR", f"METHOD:{method}", f"PRODID:{prodid}", "VERSION:2.0", "BEGIN:VTIMEZONE", "TZID:Europe/Budapest",
             "BEGIN:DAYLIGHT", "DTSTART:19700329T020000", "END:DAYLIGHT", "END:VTIMEZONE", "BEGIN:VEVENT", *([f"UID:{uid}"] if uid else []),
             f"DTSTART{start}", f"DTEND{end}", f"SUMMARY:{summary}", *([extra] if extra else []), "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines)


VET = 'ORGANIZER;CN="Minta Rendelő: Kisállat":MAILTO:minta@example.com\r\nLOCATION:Minta utca 1\\, 1111 Bu\r\n dapest'
FLIGHT_PAGE = """<html><body><div itemscope itemtype="http://schema.org/FlightReservation">
<meta itemprop="reservationNumber" content="ABC123"><div itemprop="underName" itemscope itemtype="http://schema.org/Person"><meta itemprop="name" content="MINTA MARIA"></div>
<div itemprop="reservationFor" itemscope itemtype="http://schema.org/Flight"><meta itemprop="flightNumber" content="1234">
<div itemprop="airline" itemscope itemtype="http://schema.org/Airline"><meta itemprop="name" content="MINTA AIR"><meta itemprop="iataCode" content="LX"></div>
<div itemprop="departureAirport" itemscope itemtype="http://schema.org/Airport"><meta itemprop="name" content="Budapest"><meta itemprop="iataCode" content="BUD"></div>
<meta itemprop="departureTime" content=""><div itemprop="arrivalAirport" itemscope itemtype="http://schema.org/Airport"><meta itemprop="name" content="Zurich"><meta itemprop="iataCode" content="ZRH"></div>
</div><meta itemprop="airplaneSeat" content="%s"></div></body></html>"""
HOTEL_PAGE = """<p>x</p><script type="application/ld+json">{"@context":"http://schema.org","@type":"LodgingReservation","reservationNumber":"9988776655",
"reservationStatus":"http://schema.org/ReservationConfirmed","reservationFor":{"@type":"LodgingBusiness","name":"Minta Hotel &amp; Spa",
"address":{"@type":"PostalAddress","streetAddress":"Fő utca 5.","addressLocality":"Mintaváros","postalCode":"9999"}},
"checkinTime":"2027-02-10T14:00:00+01:00","checkoutTime":"2027-02-13T10:00:00+01:00"}</script>"""


def boarding(seat):
    return ("noreply@boardingpass.swiss.com", "Boarding pass for your flight | BUD to ZRH on January 20, 2027",
            f"We have issued the boarding pass. Status M/M Economy Gate .... Boarding Group GROUP 4 Seat {seat} 20JAN27 LX 1234 operated by MINTA BALTIC "
            "BUD ZRH Budapest Zurich 09:45 11:25 Terminal 2A Boarding 09:20 Gate closes 09:30 Booking code ABC123 Ticket", [], FLIGHT_PAGE % seat)


def checkin(route, times, code="ABC123", day="20.01.2027"):
    return ("flight.service@information.swiss.com", "Your flight is ready for check-in | From Budapest to New York",
            f"Booking code: {code} Check in for your flight Travel details {day} 1 stop(s) {route} Budapest New York {times} Baggage", [], "")


def wizz_table(first="-", second="-"):
    return (f"Járat visszaigazoló kódja: QWE12X Utas adatai Megszólítás Utónév Vezetéknév Útvonal Kézipoggyász Feladott poggyász Ülőhely MR Minta Janos BUD-MXP 1/40x30x20 0 {first} "
            f"MXP-BUD 1/40x30x20 0 - MS Minta Maria BUD-MXP 1/40x30x20 0 {second} MXP-BUD 1/40x30x20 0 - Járat adatai ODAÚT Járat száma: W6 1234 Indulási hely: Érkezési hely: "
            "Budapest – 2B terminál (BUD) Milánó Malpensa – 1-es terminál (MXP) 2027. 01. 19. 6:00 2027. 01. 19. 7:45 VISSZAÚT Járat száma: W6 1235 Indulási hely: Érkezési hely: "
            "Milánó Malpensa – 1-es terminál (MXP) Budapest – 2B terminál (BUD) 2027. 01. 22. 22:50 2027. 01. 23. 0:35 GONDOSKODUNK Fizetés dátuma 2027. 01. 10. M2 123 megerősítve 25560 HUF")


def wizz_delay(start, end, days):
    return ("noreply@notifications.wizzair.com", "Wizz Air Important Message",
            "We're sorry, your flight has been delayed. Minta Janos Reservation code: QWE12X Updated travel information: MXP BUD Milan Malpensa Airport Budapest Airport "
            f"{start} W6 1235 {end} {days} All times are displayed in local time zones.", [], "")


MAILS = {
    "vet_new": ("minta@mail.booked4.us", "Új foglalás", NAME, [ics("Oltás 2027. 01. 18. 18:00", ":20270118T170000Z", ":20270118T172000Z", "aaaa-1", extra=VET)], ""),
    "vet_moved": ("minta@mail.booked4.us", "Foglalás módosítása", NAME, [ics("Oltás 2027. 01. 18. 17:50", ":20270118T165000Z", ":20270118T171000Z", "aaaa-1", extra=VET)], ""),
    "vet_cancelled": ("minta@mail.booked4.us", "Foglalás törlése", NAME, [ics("Oltás", ":20270118T165000Z", ":20270118T171000Z", "aaaa-1", "CANCEL")], ""),
    "theatre": ("noreply@mailhutr.interticket.com", "Jegy.hu - Vásárlás visszaigazolása",
        f"{NAME} A vásárlás részletei MINTA DARAB Előadóhely: Minta Színház Előadás dátuma: 2027. február 5. péntek, 19:00 Mobiljegyek "
        "Földszint Közép 7. sor 13. szék 9 900 Ft + szolgáltatási díj Földszint Közép 7. sor 14. szék 9 900 Ft + szolgáltatási díj "
        "A megvásárolt jegyek nyomtatható változata Vásárlás azonosító: 12345678 Banki",
        [ics("MINTA DARAB", ";TZID=Europe/Budapest:20270205T190001", ";TZID=Europe/Budapest:20270205T210001", method="PUBLISH", extra="LOCATION:1111 Budapest\\, Minta tér 3.")], ""),
    "theatre_reminder": ("hirek@mailhutr.interticket.com", "Jegy.hu - Esemény emlékeztető",
        f"{NAME} Az esemény részletei MINTA DARAB Előadóhely: Minta Színház Előadás dátuma: 2027. február 5. péntek, 19:00 Mobiljegyek A megvásárolt jegyek", [], ""),
    "concert_old": ("noreply@mailhutr.interticket.com", "InterTicket - Visszaigazolás vásárlásról",
        "Megvásárolt jegyek / bérletek részletei MINTA ZENEKAR Előadóhely: Minta Aréna térkép Előadás dátuma: 2027. május 26. szerda, 20:00 "
        "Jegyek adatai: E kapu - 19 000 Ft + 970 Ft kényelmi díj E kapu - 19 000 Ft + 970 Ft kényelmi díj Ossza meg facebookon! Összesen", [], ""),
    "pass": ("noreply@mavcsoport.hu", "Sikeres megrendelés",
        "A jegyvásárlás azonosító száma: 1234567890. A vásárlás részletei: módosulhat. Minta Mária Pest Megyebérlet Teljesárú, Pest Megyebérlet Teljesárú "
        "Érvényes: 2027.01.11. 00:00 - 2027.02.10. 23:59 Pest megye Utazók: 9 450 HUF", [], ""),
    "boarding": boarding("17E"), "boarding2": boarding("17F"),
    "checkin": checkin("BUD JFK", "09:45 16:35"), "checkin_back": checkin("JFK BUD", "21:45 14:30", day="28.01.2027"),
    "gate": ("flight.service@information.swiss.com", "Departure from gate F11 | Your flight to Zurich",
        "Booking code: ABC123 Your flight LX1234 from Budapest to Zurich on 20 January 2027 at 09:45 will depart from gate F11.", [], ""),
    "train": ("webmaster@trenitalia.it", "Your Trenitalia Ticket",
        "Purchase confirmation Conferma ordine Trenitalia Leonardo express of 14/02/2027 Roma Termini (05:20) - Fiumicino Aeroporto (05:52) Passenger x Ticket Code 1234567890 Buyer", [], ""),
    "hotel": ("noreply@hotel.example", "Your booking is confirmed", "Thank you", [], HOTEL_PAGE),
    "clinic": ("noreply@klinika.example", "Sikeres Foglalás",
        "Foglalását sikeresen rögzítettük az alábbi időpont(ok)ra. Ügyszám: M00000001.1 Telephely: Minta Klinika Cím: 1111 Budapest, Minta út 1 "
        "Orvos: Dr. Minta Vizsgálattípus: Szemészet - vizsgálat Idõ: 2027.01.19 12:00 - 12:30 A VIZSGÁLATTAL", [], ""),
    "course": ("info@suli.example", "Haladó Tanfolyam Foglalásod jóváhagyására vár", "Kedves Minta, a foglalásod (1111 Budapest, Minta út 2. ,2027.01.25. 18:00) jóváhagyásra vár.", [], ""),
    "museum": ("tickets@museum.example", "Your MINTA Tickets are Here: Confirmation ID 20270118-44", "Order Date: 01/10/27 Confirmation ID: 20270118-44 Adult 01/22/27 7:00 PM $57.00", [], ""),
    "meeting": ("fonok@example.com", "Meeting időpont", "x", [ics("Heti megbeszélés", ":20270118T090000Z", ":20270118T100000Z", "m1", prodid="-//Google Inc//Google Calendar 70.9054//EN")], ""),
    "past": ("info@suli.example", "Sikeres foglalás", "Foglalásod rögzítettük: 2027.01.10. 18:00", [], ""),
    "newsletter": ("hirlevel@example.com", "Koncertjegyek: foglalj most!", "A koncert időpontja 2027.03.01. 19:00", [], ""),
    "shop": ("info@bolt.example", "Rendelés visszaigazolása", "Köszönjük, hogy nálunk vásároltál! Várható kiszállítás: 2027.01.20.", [], ""),
    "wizz": ("noreply@wizzair.com", "Foglalás visszaigazolása: QWE12X", wizz_table(), [], ""),
    "wizz_seats": ("noreply@wizzair.com", "Foglalás visszaigazolása: QWE12X", wizz_table("12A", "12B"), [], ""),
    "wizz_en": ("noreply@wizzair.com", "Your travel itinerary: QWE12X",
        "Flight confirmation code: QWE12X Passenger info MR Minta Janos BUD-TGM 1/40x30x20 1/55x40x23 0 - Flight details GOING OUT Flight Number: W6 4321 "
        "Departs from: Arrives to: Budapest - Terminal 2B (BUD) Tirgu Mures (TGM) 04/02/2027 08:30 04/02/2027 10:30 YOU ARE PROTECTED Payment date 18/01/2027", [], ""),
    "wizz_checkin": ("noreply@wizzair.com", "Az utasfelvétel elkezdődött! QWE12X",
        "Közeleg Wizz Air-járatod indulásának időpontja. Indulási hely: Érkezési hely: Budapest - 2B terminál (BUD) Milánó Malpensa - 1-es terminál (MXP) "
        "2027-01-19T06:00:00 2027-01-19T07:45:00 Kérjük, ne felejtsd el", [], ""),
    "wizz_delay": wizz_delay("23:40", "01:25", "01/22/2027 01/23/2027"),
    "wizz_delay_midnight": wizz_delay("00:20", "02:05", "01/23/2027 01/23/2027"),
    "wizz_ad": ("noreply@wizzair.com", "Hasznos információk az ülőhelyekről", "Itt az idő az ülőhelyválasztásra Kedves Minta! 2027. 01. 19. 6:00", [], ""),
    "ryanair": ("Itinerary@ryanair.com", "Ryanair Utazási segéd",
        "myRyanair Rendeltetési hely:: Nürnberg Foglalási szám: QWE12X Az Ön járatának információja Nürnberg FR1234 Budapest - Nürnberg 08/02/2027 Indulás - 06:50 Érkezés - 08:15 (BUD) - (NUE) "
        "Budapest FR1235 Nürnberg - Budapest 11/02/2027 Indulás - 16:45 Érkezés - 18:05 (NUE) - (BUD) Utas(ok): Úr MINTA JÁNOS ● Odaút: FR1234 Bizonylat: 12883.00 HUF", [], ""),
    "booking": ("noreply@booking.com", "🛄 Köszönjük! Minta Residences-beli foglalása visszaigazolva",
        "Visszaigazolás száma: 1234567890 PIN: 1111 (Bizalmas) Köszönjük, Mária! Mintavárosban lefoglalt szállását visszaigazolták. A szállásadó Minta Residences már várja, hogy február 28. legyen. "
        "2027. február 24., 23:59-ig (CEST) INGYEN lemondhatja Minta Residences Foglalás részletei Bejelentkezés 2027. február 28. (V) (14:00 - 22:00) Kijelentkezés 2027. március 2. (K) (08:30 - 11:00) "
        "Az Ön foglalása 2 éjszaka, 1 szoba Elhelyezkedés Minta utca 2, Mintaváros, 22408, Szerbia Telefon +360000000 Lemondási díj", [], ""),
    "booking_moved": ("noreply@booking.com", "Értesítés az Ön Minta Residences-beli foglalásáról",
        "Visszaigazolás száma: 1234567890 PIN-kód: 1111 Foglalását sikeresen módosítottuk 2027. január 14. (Cs) a foglalás módosításának időpontja Bejelentkezés 2027. március 1. (H) (14:00 - 22:00) "
        "Kijelentkezés 2027. március 3. (Sze) (08:30 - 11:00) 1 Standard stúdió Lemondás esetén", [], ""),
    "booking_reminder": ("noreply@booking.com", "Ne feledje: útja már a küszöbön van",
        "Visszaigazolás száma: 1234567890 PIN: 1111 Készen áll Minta Residences szálláshelyére? Visszaigazolási szám 1234567890 PIN-kód 1111 Bejelentkezés 2027. márc. 1. (H) 14:00 órától 22:00 óráig "
        "Kijelentkezés 2027. márc. 3. (Sze) 08:30 órától 11:00 óráig Foglalás kezelése", [], ""),
    "booking_en": ("noreply@booking.com", "🛄 Thanks! Your booking is confirmed at Minta Chic",
        "Confirmation: 2234567890 PIN: 1111 Thanks! You can cancel for FREE until 28 April 2027 23:59 [CEST]. Reservation details Check-in Friday 30 April 2027 (14:00 - 20:00) Check-out Sunday 2 May 2027 (until 11:00) "
        "Your reservation 2 nights Location 28 Minta, Novi Sad, 21000, Serbia Phone +38100000", [], ""),
    "booking_cancelled": ("noreply@booking.com", "Booking cancelled for Minta Chic",
        "Confirmation number: 2234567890 PIN code: 1111 Your booking has been successfully cancelled for free Check-in Friday 30 April 2027 Check-out Sunday 2 May 2027 Booking number 2234567890", [], ""),
    "booking_ad": ("email.campaign@sg.booking.com", "Mária, válasszon egy szállást Újvidéken", "Bejelentkezés 2027. ápr. 30. (P) Kijelentkezés 2027. máj. 3. (H) Keresés folytatása", [], ""),
    "airbnb": ("automated@airbnb.com", "Confirmed: Your reservation for 11–14 Jul",
        "You’re all set for Roma \u00ad \u00ad You’re all set for Roma Minta, Stanza doppia Room hosted by Minta Check-in Sun 11 Jul After 13:00 Checkout Wed 14 Jul By 10:00 Address Via Minta, 4, 00185 Roma RM", [], ""),
    "airbnb_reminder": ("automated@airbnb.com", "Reservation reminder – 11 July 2027",
        "Pack your bags! It’s almost time for your trip to Rome, Italy. Minta, Stanza doppia Room hosted by Minta Check-in Sun 11 Jul After 13:00 Checkout Wed 14 Jul By 10:00 "
        "Address Via Minta, 4, 00185 Roma RM, Italy Get directions View full itinerary Guests 2 adults Reservation code HMTESTTEST Change reservation", [], ""),
    "airbnb_old": ("automated@airbnb.com", "Reservation confirmed for Szeged",
        "You’re all set for Szeged 2-Minta & Peace Central Szeged Entire home/flat hosted by Minta Check-in Sat 2 Jan 15:00 Checkout Mon 4 Jan 11:00 Guests 2 adults Reservation code: HMTESTTES2", [], ""),
    "airbnb_cancelled": ("automated@airbnb.com", "Airbnb Reservation Cancelled",
        "Your reservation has been cancelled Reservation cancelled Minta, Stanza doppia 11–14 Jul 2 adults We've sent your refund to VISA. Free cancellation before 14:00 on 26 May.", [], ""),
    "airbnb_request": ("automated@airbnb.com", "Booking request sent for Minta", "Your request was sent This is not a confirmed booking – at least not yet. Minta Room hosted by Minta Dates Sunday 11 July 2027 Wednesday 14 July 2027", [], ""),
}
