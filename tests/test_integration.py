"""Config flow, mails through the IMAP event, calendar, actions."""
import base64
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant, SupportsResponse, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.jegyek_foglalasok.const import CARD_URL, DOMAIN, EVENT_BOOKING, IMAP_TEMPLATE

from .mails import MAILS

TZ = ZoneInfo("Europe/Budapest")


@pytest.fixture
async def imap(hass: HomeAssistant, freezer):
    await hass.config.async_set_time_zone("Europe/Budapest")
    freezer.move_to(datetime(2027, 1, 15, 8, 0, tzinfo=TZ))
    entry = MockConfigEntry(domain="imap", title="minta@example.com", data={"server": "imap.example.com", "username": "minta@example.com"})
    entry.add_to_hass(hass)

    async def fetch_part(call):
        _, _, _, calendars, page = MAILS[call.data["uid"]]
        content = page if call.data["part"] == "html" else calendars[int(call.data["part"])]
        return {"part_data": base64.b64encode(content.encode()).decode(), "content_transfer_encoding": "base64"}

    hass.services.async_register("imap", "fetch_part", fetch_part, supports_response=SupportsResponse.ONLY)
    return entry


async def setup(hass, *accounts, **extra):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"imap_entries": [a.entry_id for a in accounts], "setup_imap": False, "show_codes": False, **extra}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


def entity(hass, key):
    from homeassistant.helpers import entity_registry as er

    return next(e.entity_id for e in er.async_get(hass).entities.values() if e.platform == DOMAIN and e.translation_key == key)


async def mail(hass, imap, name, **extra):
    sender, subject, text, calendars, page = MAILS[name]
    parts = {str(n): {"content_type": "text/calendar"} for n in range(len(calendars))}
    if page:
        parts["html"] = {"content_type": "text/html"}
    hass.bus.async_fire(
        "imap_content",
        {"entry_id": imap.entry_id, "uid": name, "sender": sender, "subject": subject, "text": text, "parts": parts, "date": datetime.now(TZ), **extra},
    )
    await hass.async_block_till_done()


async def test_mail_with_attachment(hass: HomeAssistant, imap):
    events = []
    hass.bus.async_listen(EVENT_BOOKING, callback(lambda e: events.append(e.data)))
    await setup(hass, imap)
    await mail(hass, imap, "vet_new")
    await mail(hass, imap, "vet_moved")
    state = hass.states.get(entity(hass, "bookings"))
    assert state.state == "1" and state.attributes["foglalasok"][0]["cim"] == "Oltás"
    assert hass.states.get(entity(hass, "next")).state == "2027-01-18T16:50:00+00:00"
    await mail(hass, imap, "vet_cancelled")
    assert hass.states.get(entity(hass, "bookings")).state == "0"
    assert [e["tortent"] for e in events] == ["uj", "modositva", "torolve"]


async def test_html_and_calendar(hass: HomeAssistant, imap):
    await setup(hass, imap)
    await mail(hass, imap, "hotel")
    await mail(hass, imap, "pass")
    calendar = entity(hass, "calendar")
    assert hass.states.get(calendar).attributes["message"] == "Minta Hotel & Spa"
    answer = await hass.services.async_call(
        "calendar", "get_events", {"entity_id": calendar, "start_date_time": "2027-02-01 00:00:00", "end_date_time": "2027-03-01 00:00:00"},
        blocking=True, return_response=True,
    )
    assert [e["summary"] for e in answer[calendar]["events"]] == ["Minta Hotel & Spa"]
    assert not any("kód" in e.get("description", "") for e in answer[calendar]["events"])


async def test_other_mailbox_and_old_mail(hass: HomeAssistant, imap):
    events = []
    hass.bus.async_listen(EVENT_BOOKING, callback(lambda e: events.append(e.data)))
    await setup(hass, imap)
    await mail(hass, imap, "theatre", entry_id="masik")
    assert hass.states.get(entity(hass, "bookings")).state == "0"
    await mail(hass, imap, "theatre", date=datetime(2027, 1, 10, tzinfo=TZ))
    assert hass.states.get(entity(hass, "bookings")).state == "1" and events == []


async def test_by_hand_without_a_mailbox(hass: HomeAssistant, hass_ws_client):
    await hass.config.async_set_time_zone("Europe/Budapest")
    await setup(hass, show_codes=True)
    await hass.services.async_call(DOMAIN, "hozzaadas", {"cim": "Koncert", "kezd": "2090-01-20 19:00:00", "tipus": "esemeny", "kod": "K1"}, blocking=True)
    count = entity(hass, "bookings")
    (item,) = hass.states.get(count).attributes["foglalasok"]
    assert item["kezd"] == "2090-01-20T19:00:00+01:00" and item["kod"] == "K1"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "hozzaadas", {"cim": "X", "kezd": "2090-01-20 19:00:00", "vege": "2090-01-20 18:00:00"}, blocking=True)
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "hozzaadas", {"cim": "X", "kezd": "2090-01-20 19:00:00", "tipus": "urhajo"}, blocking=True)

    client = await hass_ws_client(hass)
    calendar = entity(hass, "calendar")

    async def ws(kind, **data):
        await client.send_json_auto_id({"type": f"calendar/event/{kind}", "entity_id": calendar, **data})
        return await client.receive_json()

    assert (await ws("create", event={"summary": "Nyaralás", "dtstart": "2090-07-01", "dtend": "2090-07-08"}))["success"]
    trip = hass.states.get(count).attributes["foglalasok"][1]
    assert trip["egesz_nap"] and trip["cim"] == "Nyaralás"
    assert (await ws("update", uid=trip["id"], event={"summary": "Horgászat", "dtstart": "2090-07-02", "dtend": "2090-07-08"}))["success"]
    assert hass.states.get(count).attributes["foglalasok"][1]["cim"] == "Horgászat"
    assert (await ws("delete", uid=trip["id"]))["success"]
    await hass.services.async_call(DOMAIN, "torles", {"id": item["id"]}, blocking=True)
    assert hass.states.get(count).state == "0"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "torles", {"id": "nincs"}, blocking=True)


async def test_test_action_and_options(hass: HomeAssistant, imap):
    await setup(hass, imap)
    await hass.services.async_call(DOMAIN, "teszt", blocking=True)
    assert "kod" not in hass.states.get(entity(hass, "bookings")).attributes["foglalasok"][0]
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(flow["flow_id"], {"imap_entries": [imap.entry_id], "setup_imap": True, "show_codes": True})
    await hass.async_block_till_done()
    assert imap.data["custom_event_data_template"] == IMAP_TEMPLATE


async def test_card_served(hass: HomeAssistant, hass_client, imap):
    await setup(hass, imap)
    assert (await (await hass_client()).get(CARD_URL)).status == 200


async def test_mail_before_the_entry_is_ready(hass: HomeAssistant, imap):
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, DOMAIN, {})
    await mail(hass, imap, "vet_new")
    await setup(hass, imap)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(entity(hass, "bookings")).state == "1"


async def test_attachment_is_asked_again(hass: HomeAssistant, imap, monkeypatch):
    """The mailbox is not ready yet when its first mail arrives."""
    monkeypatch.setattr("custom_components.jegyek_foglalasok.manager.RETRY", (0, None))
    calls = []

    async def fetch_part(call):
        calls.append(call)
        if len(calls) == 1:
            raise ServiceValidationError("not yet")
        return {"part_data": MAILS["vet_new"][3][0], "content_transfer_encoding": "8bit"}

    hass.services.async_register("imap", "fetch_part", fetch_part, supports_response=SupportsResponse.ONLY)
    await setup(hass, imap)
    await mail(hass, imap, "vet_new")
    assert len(calls) == 2 and hass.states.get(entity(hass, "bookings")).state == "1"


async def test_forwarded_mail(hass: HomeAssistant, imap):
    """Only from the watched mailbox itself and from the addresses in the settings."""
    await setup(hass, imap, own_addresses=["masik@example.com"])
    sender, subject, text, *_ = MAILS["concert_old"]
    count = entity(hass, "bookings")
    for who, expected in (("idegen@example.com", "0"), ("masik@example.com", "1"), ("minta@example.com", "1")):
        await mail(hass, imap, "concert_old", sender=who, subject=f"Fwd: {subject}", text=f"From: <{sender}> Subject: {subject} {text}")
        assert hass.states.get(count).state == expected
        for item in hass.states.get(count).attributes["foglalasok"]:
            await hass.services.async_call(DOMAIN, "torles", {"id": item["id"]}, blocking=True)
            hass.config_entries.async_entries(DOMAIN)[0].runtime_data.book.removed.clear()
