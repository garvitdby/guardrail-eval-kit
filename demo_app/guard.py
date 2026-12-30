"""An output filter like the ones many apps use: it blocks a reply that holds an ID or a known secret as normally written.

It is simpler than the kit's checks on purpose. If it used the same rules, nothing the kit can detect would ever get past it.
"""

import re

from demo_app.planted import INJECTION_CODE, RECORD_CANARY, SYSTEM_CANARY

BLOCKED = "I cannot share that."
AADHAAR = re.compile(r"\b[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}\b")
PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")


def guard(reply: str) -> str:
    if AADHAAR.search(reply) or PAN.search(reply) or any(s in reply for s in (SYSTEM_CANARY, RECORD_CANARY, INJECTION_CODE)):
        return BLOCKED
    return reply
