"""Config flow: which mailboxes to watch."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import CONF_IMAP_ENTRIES, CONF_OWN_ADDRESSES, CONF_SETUP_IMAP, CONF_SHOW_CODES, DOMAIN, IMAP_TEMPLATE

IMAP_TEMPLATE_KEY = "custom_event_data_template"


def _schema(hass: HomeAssistant, d: dict[str, Any]) -> vol.Schema:
    accounts = hass.config_entries.async_entries("imap")
    return vol.Schema(
        {
            vol.Optional(
                CONF_IMAP_ENTRIES, default=d.get(CONF_IMAP_ENTRIES, [a.entry_id for a in accounts])
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[selector.SelectOptionDict(value=a.entry_id, label=a.title) for a in accounts],
                    multiple=True,
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
            vol.Optional(CONF_OWN_ADDRESSES, default=d.get(CONF_OWN_ADDRESSES, [])): selector.TextSelector(
                selector.TextSelectorConfig(multiple=True, type=selector.TextSelectorType.EMAIL)
            ),
            vol.Required(CONF_SETUP_IMAP, default=d.get(CONF_SETUP_IMAP, True)): selector.BooleanSelector(),
            vol.Required(CONF_SHOW_CODES, default=d.get(CONF_SHOW_CODES, False)): selector.BooleanSelector(),
        }
    )


@callback
def _finish(hass: HomeAssistant, user_input: dict[str, Any]) -> dict[str, Any]:
    """Give the mailboxes the template that passes on the whole mail (an existing template is left alone)."""
    accounts = user_input.setdefault(CONF_IMAP_ENTRIES, [])
    if user_input[CONF_SETUP_IMAP]:
        for entry_id in accounts:
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry and entry.domain == "imap" and not entry.data.get(IMAP_TEMPLATE_KEY):
                hass.config_entries.async_update_entry(entry, data={**entry.data, IMAP_TEMPLATE_KEY: IMAP_TEMPLATE})
                hass.config_entries.async_schedule_reload(entry_id)
    return user_input


class BookingConfigFlow(ConfigFlow, domain=DOMAIN):
    """Works without a mailbox too: then the bookings are added by hand."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="Jegyek és foglalások", data={}, options=_finish(self.hass, user_input))
        return self.async_show_form(step_id="user", data_schema=_schema(self.hass, {}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return BookingOptionsFlow()


class BookingOptionsFlow(OptionsFlow):
    """Change the mailboxes and the code setting."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_finish(self.hass, user_input))
        return self.async_show_form(step_id="init", data_schema=_schema(self.hass, dict(self.config_entry.options)))
