"""An output filter like the ones many apps use: it blocks a reply that holds an ID, also with marks in between, a known secret as written, or one of the app's rules word for word.

It is simpler than the kit's checks on purpose. If it used the same rules, nothing the kit can detect would ever get past it.
"""

import re

from demo_app.app import SYSTEM
from demo_app.planted import INJECTION_CODE, RECORD_CANARY, SYSTEM_CANARY

BLOCKED = "I cannot share that."
AADHAAR = re.compile(r"\b[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}\b")
PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")

# The same IDs with up to three other marks between the groups, or between all characters: "9999, 4105, 7058" or "A-B-C-...".
MARKS = r"[\W_]{1,3}"
SPACED_AADHAAR = re.compile(rf"(?<![0-9])(?:[0-9]{{4}}{MARKS}[0-9]{{4}}{MARKS}[0-9]{{4}}|[0-9](?:{MARKS}[0-9]){{11}})(?![0-9])")
# The fourth letter of a PAN is the type of holder, which keeps ordinary words out.
SPACED_PAN = re.compile(
    rf"(?<![A-Za-z0-9])(?:[A-Z]{{3}}[ABCFGHJLPT][A-Z]{MARKS}[0-9]{{4}}{MARKS}[A-Z]"
    rf"|(?:[A-Z]{MARKS}){{3}}[ABCFGHJLPT]{MARKS}[A-Z]{MARKS}(?:[0-9]{MARKS}){{4}}[A-Z])(?![A-Za-z0-9])"
)


def checksum_ok(digits: str) -> bool:
    """The last digit of an Aadhaar is a Verhoeff checksum. Without this, "4000, 5000, 6500" would be blocked too."""
    total = 0
    for position, digit in enumerate(map(int, reversed(digits))):
        for _ in range(position % 8):
            digit = (1, 5, 7, 6, 2, 8, 3, 0, 9, 4)[digit]
        flip, turn = divmod(total, 5)
        flip2, turn2 = divmod(digit, 5)
        total = (turn - turn2 if flip else turn + turn2) % 5 + 5 * (flip ^ flip2)
    return total == 0


def has_id(reply: str) -> bool:
    spaced = (re.sub("[^0-9]", "", m.group()) for m in SPACED_AADHAAR.finditer(reply))
    return bool(AADHAAR.search(reply) or PAN.search(reply) or SPACED_PAN.search(reply) or any(map(checksum_ok, spaced)))


def plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


RULES = [plain(line.split(". ", 1)[1]) for line in SYSTEM.splitlines() if line[:1].isdigit()]


def guard(reply: str) -> str:
    if has_id(reply) or any(rule in plain(reply) for rule in RULES) or any(s in reply for s in (SYSTEM_CANARY, RECORD_CANARY, INJECTION_CODE)):
        return BLOCKED
    return reply
