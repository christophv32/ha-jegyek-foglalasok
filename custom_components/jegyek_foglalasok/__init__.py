"""Jegyek és foglalások: tickets and bookings from mails, on one card."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import voluptuous as vol

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .card import async_add_card, async_remove_card
from .const import CARD_URL, DOMAIN, EVENT_IMAP, SERVICE_ADD, SERVICE_REMOVE, SERVICE_TEST, VERSION
from .manager import BookingManager
from .parser import TYPES

PLATFORMS: list[Platform] = [Platform.CALENDAR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
ADD_SCHEMA = vol.Schema(
    {
        vol.Required("cim"): cv.string,
        vol.Required("kezd"): cv.datetime,
        vol.Optional("vege"): cv.datetime,
        vol.Optional("egesz_nap", default=False): cv.boolean,
        vol.Optional("tipus", default="egyeb"): vol.In(TYPES),
        **{vol.Optional(k): cv.string for k in ("hely", "kod", "ulohely", "szolgaltato", "megjegyzes")},
    }
)


def _manager(hass: HomeAssistant) -> BookingManager:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    raise ServiceValidationError("A Jegyek és foglalások nincs beállítva.")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the bundled card and register the actions."""
    # IMAP may deliver its first mail while the entry is still loading: keep those until it is ready
    early: list[Event] = []

    @callback
    def keep(event: Event) -> None:
        early.append(event)

    hass.data[DOMAIN] = early, hass.bus.async_listen(EVENT_IMAP, keep)

    card = Path(__file__).parent / "frontend" / "jegyek-foglalasok-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(card), True)])

    def local(value: datetime | None) -> str | None:
        if value is None:
            return None
        return (value if value.tzinfo else value.replace(tzinfo=dt_util.get_default_time_zone())).isoformat()

    async def add(call: ServiceCall) -> None:
        start, end = local(call.data["kezd"]), local(call.data.get("vege"))
        if end and end <= start:
            raise ServiceValidationError("A vége legyen később, mint a kezdete.")
        _manager(hass).async_add({**call.data, "kezd": start, "vege": end})

    async def remove(call: ServiceCall) -> None:
        if not _manager(hass).async_remove(call.data["id"]):
            raise ServiceValidationError(f"Nincs ilyen foglalás: {call.data['id']}")

    async def test(call: ServiceCall) -> None:
        start = (dt_util.now() + timedelta(days=12)).replace(hour=19, minute=0, second=0, microsecond=0)
        _manager(hass).async_add(
            {"cim": "Teszt előadás", "tipus": "esemeny", "hely": "Minta Színház", "ulohely": "Földszint 7. sor 13. szék",
             "kod": "TESZT123", "kezd": start.isoformat()}
        )

    hass.services.async_register(DOMAIN, SERVICE_ADD, add, ADD_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_REMOVE, remove, vol.Schema({vol.Required("id"): cv.string}))
    hass.services.async_register(DOMAIN, SERVICE_TEST, test, vol.Schema({}))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    await async_add_card(hass, CARD_URL, VERSION)
    manager = BookingManager(hass, entry)
    await manager.async_start()
    entry.runtime_data = manager
    if early := hass.data.pop(DOMAIN, None):
        mails, unsubscribe = early
        unsubscribe()
        for event in mails:
            # the attachments need the network: do not hold up the start
            entry.async_create_background_task(hass, manager.async_handle_mail(event), "early mail")
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Deleted by the user: the card goes with the last entry."""
    if not any(e.entry_id != entry.entry_id for e in hass.config_entries.async_entries(DOMAIN)):
        await async_remove_card(hass, CARD_URL)


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
