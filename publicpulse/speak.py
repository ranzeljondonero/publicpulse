"""Turn government data into words a person would say, without tripping spam filters."""
from __future__ import annotations

import re

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
    "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
}
_BY_NAME = {v.lower(): k for k, v in STATES.items()}
_BY_NAME.update({"washington dc": "DC", "washington, d.c.": "DC", "d.c.": "DC"})

# "New" is a spam-trigger word, so these states are said by their initials.
_SAY_AS = {"DC": "DC", "NY": "NY", "NJ": "NJ", "NM": "NM", "NH": "NH"}


def state_code(value: str) -> str:
    """'texas' / 'TX' / 'Texas ' -> 'TX'. '' if it isn't a US state."""
    v = (value or "").strip()
    if v.upper() in STATES:
        return v.upper()
    return _BY_NAME.get(v.lower(), "")


def state_word(code: str) -> str:
    return _SAY_AS.get(code, STATES.get(code, ""))


def article(next_word: str) -> str:
    """a / an, by sound: 'an Ohio', 'an NY', 'an 8M', 'an 11M', 'a 1.4M'."""
    w = (next_word or "").strip()
    if re.match(r"(8|11|18)(?![0-9])|8", w):
        return "an"
    if re.match(r"N[YJMH]\b|DC\b", w):          # said as letters: "en-why", "dee-see"
        return "an" if w.startswith("N") else "a"
    return "an" if re.match(r"[AEIOaeio]", w) else "a"


def amount_spoken(usd: float) -> str:
    """1_400_000 -> '1.4M', 12_600_000 -> '13M'. Never a $ sign: it's a classic spam trigger."""
    m = usd / 1e6
    if m >= 10:
        return f"{round(m)}M"
    if m >= 1:
        return f"{m:.1f}".rstrip("0").rstrip(".") + "M"
    return f"{round(usd / 1e3)}K"


# ----------------------------------------------------------------------------- federal agencies

_SUB_AGENCY = [
    (r"corps of engineers", "the Army Corps"), (r"department of the army", "the Army"),
    (r"department of the navy", "the Navy"), (r"department of the air force", "the Air Force"),
    (r"defense logistics", "DLA"), (r"federal emergency management", "FEMA"), (r"coast guard", "the Coast Guard"),
    (r"national park service", "the Park Service"), (r"forest service", "the Forest Service"),
    (r"national institutes of health", "NIH"), (r"federal aviation", "the FAA"),
    (r"bureau of prisons|federal prison", "the Bureau of Prisons"), (r"customs and border", "Border Protection"),
    (r"bureau of reclamation", "the Bureau of Reclamation"), (r"centers for disease control", "the CDC"),
]
_AGENCY = [
    (r"veterans affairs", "the VA"), (r"general services", "GSA"), (r"homeland security", "Homeland Security"),
    (r"interior", "Interior"), (r"agriculture", "the USDA"), (r"health and human", "HHS"),
    (r"national aeronautics", "NASA"), (r"department of energy", "the Energy Department"),
    (r"transportation", "the Transportation Department"), (r"justice", "the Justice Department"),
    (r"department of state", "the State Department"), (r"department of defense", "the Defense Department"),
    (r"commerce", "the Commerce Department"), (r"housing and urban", "HUD"), (r"environmental protection", "the EPA"),
]


def agency_spoken(agency: str, sub_agency: str = "") -> str:
    for pat, said in _SUB_AGENCY:
        if re.search(pat, sub_agency or "", re.I):
            return said
    for pat, said in _AGENCY:
        if re.search(pat, agency or "", re.I):
            return said
    return "a federal agency"


# NAICS prefix -> what you'd call the business. Longest prefix wins, so list specific codes first.
_NAICS_NOUN = [
    ("238160", "roofer"), ("238110", "concrete contractor"), ("238210", "electrical contractor"),
    ("238220", "mechanical contractor"), ("238910", "excavation contractor"), ("2361", "home builder"),
    ("2362", "builder"), ("2371", "utility contractor"), ("2373", "road builder"), ("23", "contractor"),
    ("3366", "shipyard"), ("4851", "transit company"), ("485", "transport company"),
    ("4931", "warehouse"), ("488", "logistics company"), ("481", "aviation company"), ("311", "food producer"), ("31", "manufacturer"), ("32", "manufacturer"),
    ("33", "manufacturer"), ("42", "supplier"), ("484", "trucking company"), ("5413", "engineering firm"),
    ("5415", "IT firm"), ("5416", "consulting firm"), ("5417", "research firm"), ("56172", "cleaning company"),
    ("5617", "building services company"), ("5613", "staffing firm"), ("562", "environmental contractor"),
    ("62", "health services company"),
]


def naics_noun(code: str) -> str:
    code = str(code or "")
    return next((noun for prefix, noun in _NAICS_NOUN if code.startswith(prefix)), "business")


# ----------------------------------------------------------------------------- spam safety

SPAM = {"free", "guarantee", "cash", "discount", "urgent", "winner", "winning", "prize", "bonus", "cheap", "deal",
        "offer", "credit", "loan", "debt", "money", "capital", "gold", "million", "billion", "new", "now", "today",
        "limited", "act", "save", "sale", "click", "instant", "amazing"}


def spam_hits(line: str) -> list[str]:
    words = re.findall(r"[A-Za-z']+", line or "")
    return sorted({w.lower() for w in words if w.lower() in SPAM or (w.lower().endswith("s") and w.lower()[:-1] in SPAM)})


def is_safe(line: str) -> bool:
    return not spam_hits(line) and not re.search(r"[$£€]", line or "")
