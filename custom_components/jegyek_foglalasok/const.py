"""Constants for the Jegyek és foglalások integration."""
from __future__ import annotations

DOMAIN = "jegyek_foglalasok"
VERSION = "0.2.0"

CONF_IMAP_ENTRIES = "imap_entries"
CONF_OWN_ADDRESSES = "own_addresses"
CONF_SETUP_IMAP = "setup_imap"
CONF_SHOW_CODES = "show_codes"

EVENT_IMAP = "imap_content"
EVENT_BOOKING = f"{DOMAIN}_esemeny"
CARD_URL = f"/{DOMAIN}/jegyek-foglalasok-card.js"

SERVICE_ADD = "hozzaadas"
SERVICE_REMOVE = "torles"
SERVICE_TEST = "teszt"

# The IMAP integration passes on only the first 2048 characters of a mail. This template
# (evaluated on the full text) cuts out the markup, so the useful part fits. It is the same
# as the one of ha-csomagfigyelo: the two can share a mailbox.
IMAP_TEMPLATE = (
    r"{{ ((text | regex_findall('(?:parcel_id=\\d+|shippingRole=\\w+)') | join(' ')) ~ ' ' ~ "
    r"(text | regex_replace('(?is)<(style|script|head)\\b.*?</\\1>', ' ') "
    r"| regex_replace('(?s)<(?![\\w.+-]+@[\\w.-]+>)[^>]+>', ' ') | regex_replace('\\s+', ' ')))[:8000] }}"
)
