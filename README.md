# Jegyek és foglalások – Home Assistant integráció

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Validate](https://github.com/christophv32/ha-jegyek-foglalasok/actions/workflows/validate.yml/badge.svg)](https://github.com/christophv32/ha-jegyek-foglalasok/actions/workflows/validate.yml)

Repülő, vonat, színház, koncert, szállás és időpontok **egy kártyán, visszaszámlálóval**. A leveleidből olvassa ki, amit pedig nem ismer fel, azt egy gombbal kézzel is felveheted. A kártya vele együtt települ.

<img src="images/kartya.png" alt="A kártya: oltás holnap, repülőút 3 nap múlva, színház, szállás" width="420">

*(A képeken minden név, járat és kód kitalált.)*

## Mit tud?

- **Visszaszámláló** a következő programig, alatta minden jegyed és foglalásod.
- **Repülőjegy**: honnan, hová, helyi idő szerint, beszállás, terminál, ülés, **kapu**, és hogy nyitva van-e a check-in.
- **Módosítás és lemondás**: ha a szolgáltató levélben jelzi, a kártyán is átíródik vagy eltűnik.
- **Naptár**: a Home Assistant naptárában is megjelenik minden.
- **Kézi felvitel** a kártya **+** gombjával.
- **Értesítés** új, módosult és törölt foglalásról.

## Mit ismer fel?

| Miből | Mit |
| --- | --- |
| **Csatolt naptárfájl** (`.ics`) | bármelyik cégtől: orvosi, fodrász- és szervizidőpont, tanfolyam, rendezvény. Időpont, helyszín, módosítás, törlés |
| **Levélbe rejtett foglalási adat** (schema.org, amelyből a Gmail is a kis kártyáit készíti) | repülő, vonat, busz, szállás, étterem, esemény, autóbérlés |
| **Jegy.hu** (InterTicket) | előadás, helyszín, időpont, ülőhelyek |
| **Lufthansa, SWISS, Austrian** | check-in, beszállókártya, kapu |
| **Wizz Air** | oda- és visszaút, terminál, ülőhely, check-in, **késés** |
| **Ryanair** | oda- és visszaút |
| **Booking.com** | szállás, cím, érkezés, távozás, módosítás, lemondás |
| **Airbnb** (angol levelek) | szállás, cím, érkezés, távozás, lemondás |
| **Trenitalia** | vonat, indulás, érkezés |
| **Visszaigazoló levelek** magyarul és angolul | ha „foglalás”, „időpont”, „booking” vagy hasonló a tárgya, és dátum **időponttal** szerepel benne |

Mindegyiket valódi levelek alapján készítettem és próbáltam ki. A Wizz Air, a Ryanair és a Booking.com mintái 2021 és 2023 közöttiek: ha a cég azóta átalakította a leveleit, írj egy hibajegyet. Más cégek (például Expedia, easyJet) akkor működnek, ha naptárfájlt vagy foglalási adatot küldenek a levélben. ⚠️ Ezeket valódi levélen még nem ellenőriztem.

A **bérleteket**, a **MÁV** és a **BKK** leveleit szándékosan kihagyja.

Nem ismert fel valamit? [Nyiss egy hibajegyet](https://github.com/christophv32/ha-jegyek-foglalasok/issues) a levél feladójával, tárgyával és szövegével, de **előtte írd át benne a nevedet, a címedet és a kódokat**. Addig is felveheted kézzel.

## Összekötés lépésről lépésre

Ha csak kézzel vinnéd fel a programjaidat, az 1. lépést kihagyhatod.

### 1. Postafiók összekötése (IMAP)

> Már használod a [Magyar csomagfigyelőt](https://github.com/christophv32/ha-csomagfigyelo) vagy más, IMAP-ra épülő integrációt? Akkor a postafiókod már össze van kötve. Csak a szűrőt kell kibővítened (lásd lent), és ugorj a 2. lépésre.

1. **Alkalmazásjelszó:** a Google-fiókodban kapcsold be a [kétlépcsős azonosítást](https://myaccount.google.com/security), majd az [alkalmazásjelszavak oldalán](https://myaccount.google.com/apppasswords) kérj egyet `Home Assistant` néven.
2. **Címke (ajánlott):** így a Home Assistant csak ezeket a leveleket látja. A Gmail keresőjében nyomd meg a szűrő ikont, másold be ezt a **Tartalmazza a szavakat** mezőbe:

   ```text
   filename:ics OR subject:(foglalás OR foglalásod OR időpont OR jegyed OR booking OR reservation OR itinerary OR boarding OR check-in OR tickets) OR from:(interticket.com OR swiss.com OR lufthansa.com OR austrian.com OR trenitalia.it OR booking.com OR airbnb.com OR wizzair.com OR ryanair.com)
   ```

   **Szűrő létrehozása** → **Címke alkalmazása** → `Jegyek`. Ha már van `Csomag` címkéd a csomagfigyelőhöz, **ugyanazt** is megadhatod, akkor nem kell új IMAP-bejegyzés.
3. **Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → IMAP**

| Mező | Mit írj be |
| --- | --- |
| Felhasználónév | a teljes e-mail-címed |
| Jelszó | a 16 betűs alkalmazásjelszó, szóközök nélkül |
| Szerver | `imap.gmail.com` |
| Port, Karakterkészlet | maradjon `993` és `utf-8` |
| Mappa | `Jegyek` (címke nélkül: `INBOX`) |
| IMAP keresés | `UNDELETED` (`INBOX` esetén maradjon `UnSeen UnDeleted`) |

**Outlook, Hotmail, Live:** a Microsoft megszüntette a jelszavas belépést, ezért ezeket az IMAP integráció nem éri el. Állíts be az Outlookban szabályt, amely a leveleket egy figyelt (például Gmail) fiókba **átirányítja** vagy **továbbítja**. A továbbított (`FW:`, `Fwd:`, `Továbbítva:`) levelet is felismeri, ha a **saját címedről** jön: az Outlookos címedet add meg a 2. lépésben a **Saját továbbító cím** mezőben.

**Több postafiók:** add hozzá mindegyiket külön, és a 2. lépésben jelöld be mindet.

### 2. Telepítés

1. HACS → jobb felső ⋮ → **Egyéni tárolók** (Custom repositories) → `https://github.com/christophv32/ha-jegyek-foglalasok`, típus: **Integration**.
2. Keresd meg a **Jegyek és foglalások** integrációt, telepítsd, és indítsd újra a Home Assistantet.
3. **Beállítások → Eszközök és szolgáltatások → Integráció hozzáadása → Jegyek és foglalások**

<img src="images/beallitas.png" alt="Az integráció beállításai" width="420">

- **Figyelt postafiókok**: amelyekre a jegyeid jönnek. Üresen is hagyhatod.
- **Saját továbbító cím**: továbbított levelet csak ezekről és a figyelt postafiókok címéről fogad el, így idegen nem tehet továbbítottnak álcázott kamu foglalást a kártyára. Ha a párod is továbbít neked jegyet, az ő címét is vedd fel.
- **Az IMAP beállítása helyettem**: hagyd bekapcsolva, ettől jönnek át a hosszú levelek teljesen.
- **Foglalási kódok megjelenítése**: alapból ki van kapcsolva. Falra szerelt tabletnél gondold meg, ki látja.

HACS nélkül: másold a `custom_components` mappában lévő mappát a `config/custom_components/` alá, majd indítsd újra.

**Működik?** Fejlesztői eszközök → Műveletek → **Jegyek és foglalások: Teszt foglalás** → felvesz egy kitalált előadást 12 nap múlvára.

A már meglévő leveleid közül csak a legutolsót dolgozza fel, a lista az új levelekkel telik meg. Régebbi jegyhez továbbítsd magadnak a levelet, vagy vedd fel kézzel.

## Kártya

Irányítópult → szerkesztés → **Kártya hozzáadása → Jegyek és foglalások**.

> **Nem látod a kártyát?** Előbb az integrációt kell hozzáadni a **Beállítások → Eszközök és szolgáltatások** alatt, a HACS csak letölti. Utána frissítsd az oldalt, telefonon zárd be és nyisd meg az alkalmazást. A kártya magától bekerül a **Beállítások → Irányítópultok → ⋮ → Erőforrások** közé. Ha az erőforrásaidat YAML-ban vezeted, neked kell felvenned: `/jegyek_foglalasok/jegyek-foglalasok-card.js`, típusa `module`.

<img src="images/szerkeszto.png" alt="A kártya szerkesztője" width="640">

```yaml
type: custom:jegyek-foglalasok-card
title: Jegyek és foglalások
design: szines         # szines | tema (a felületed színei)
hide_empty: false      # elrejtés, ha nincs foglalás
max: 6
types: []              # például [repulo, vonat] – üresen minden látszik
```

Több kártyát is kirakhatsz, például egyet csak a repülőknek (`types: [repulo]`). A gombostű térképen nyitja meg a helyszínt, az X (két koppintás) leveszi a listáról.

### Kézi felvitel

A kártya jobb felső sarkában a **+** gomb:

<img src="images/urlap.png" alt="Új foglalás űrlapja a kártyán" width="420">

A Home Assistant **Naptár** oldalán is felvehetsz és átírhatsz programokat a „Jegyek és foglalások Naptár” naptárban, automatizmusból pedig a `jegyek_foglalasok.hozzaadas` művelettel.

## Értesítések

**Egy nappal a program előtt** (a naptár alapján):

```yaml
alias: Holnapi program
triggers:
  - trigger: calendar
    event: start
    entity_id: calendar.jegyek_es_foglalasok_naptar
    offset: "-24:00:00"
actions:
  - action: notify.mobile_app_telefonod
    data:
      title: "🎫 Holnap: {{ trigger.calendar_event.summary }}"
      message: >-
        {{ as_timestamp(trigger.calendar_event.start) | timestamp_custom('%H:%M') }}
        {{ trigger.calendar_event.location or '' }}
mode: queued
```

**Új, módosult vagy törölt foglalás, kapuszám**: a `jegyek_foglalasok_esemeny` esemény `tortent` mezője `uj`, `modositva` vagy `torolve`.

```yaml
alias: Változott a foglalás
triggers:
  - trigger: event
    event_type: jegyek_foglalasok_esemeny
conditions:
  - "{{ trigger.event.data.tortent in ['modositva', 'torolve'] }}"
actions:
  - action: notify.mobile_app_telefonod
    data:
      title: "{{ '❌ Törölve' if trigger.event.data.tortent == 'torolve' else '🔔 Változás' }}: {{ trigger.event.data.cim }}"
      message: >-
        {% set f = trigger.event.data %}
        {{ f.kezd[:16] | replace('T', ' ') }} {{ 'Kapu: ' ~ f.kapu if f.kapu is defined else f.hely | default('') }}
mode: queued
```

## Entitások és műveletek

| Entitás | Tartalom |
| --- | --- |
| `calendar.jegyek_es_foglalasok_naptar` | minden foglalás naptárként |
| `sensor.jegyek_es_foglalasok_foglalasok` | a foglalások száma, a `foglalasok` attribútumban a lista |
| `sensor.jegyek_es_foglalasok_kovetkezo_foglalas` | a következő kezdete, az attribútumokban a részletek |

Műveletek: `jegyek_foglalasok.hozzaadas`, `jegyek_foglalasok.torles` (`id`), `jegyek_foglalasok.teszt`.

## Adatvédelem

- A levelek feldolgozása **teljes egészében a saját Home Assistantedben** történik, az integráció semmit nem küld ki.
- A levelek szövegét nem tárolja. A program nevét, idejét, helyét, az ülőhelyet és a foglalási kódot jegyzi meg helyben, amíg a program véget nem ér. A nevedet, címedet, telefonszámodat nem.
- A lista nem kerül be az előzmények adatbázisába.
- A térkép gomb a Google Térképet nyitja meg, de csak akkor, ha rákoppintasz.

## Tudnivalók

- A repülőjegyek ideje a **reptér helyi ideje**, a visszaszámláló ezt figyelembe veszi. A külföldi színház- vagy múzeumjegynél viszont a levél általában nem írja az időzónát, ezért azt otthoni időnek veszi.
- A csatolt naptárfájlhoz a Home Assistant egy újabb IMAP-művelete kell. A 2026.2-es verzióval próbáltam ki. Régebbin a szövegből való felismerés és a kézi felvitel akkor is működik.
- Az IMAP integráció mindig a legfrissebb levelet adja tovább. Ha két levél ugyanabban a másodpercben jön, az egyik kimaradhat.
- A naptárprogramokból (Google Naptár, Outlook) küldött megbeszélés-meghívókat kihagyja.
- A cégnevek a tulajdonosaik védjegyei. A projekt egyik céghez sem kötődik.

## Hibakeresés

```yaml
logger:
  logs:
    custom_components.jegyek_foglalasok: debug
```

Nem látszik a kártya? Lásd a [Kártya](#kártya) résznél.

## Licenc

[MIT](LICENSE)
