"""Federal contract awards to small businesses, from the free USAspending.gov API (no key needed).

Signal: "an Ohio roofer just landed a 1.4M job with the Army Corps"
Who cares: anyone selling to businesses that just got a big new job (equipment finance, staffing,
insurance, suppliers, subcontractors) and anyone selling to *other* businesses in that state, as social proof.
"""
from __future__ import annotations

import datetime
import json
import re
import time
import urllib.request

from .. import speak
from ..signal import Signal

API = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
FIELDS = ["Award ID", "Recipient Name", "Award Amount", "Base Obligation Date", "Awarding Agency",
          "Awarding Sub Agency", "generated_internal_id", "NAICS", "Description"]

# Not useful as "a business like yours just won work": finance, universities, hospitals, non-profits, government.
EXCLUDE_NAICS = re.compile(r"^(52|6113|622|813|92)")
EXCLUDE_NAME = re.compile(r"\b(bank|bancorp|credit union|insurance|university|college|hospital|health system|"
                          r"foundation|association|institute|authority|county|city of|state of|tribe|tribal)\b", re.I)
# Tagged small business in the data but part of a large prime: not a believable "small business" story.
LARGE_PRIMES = re.compile(r"\b(lockheed|raytheon|boeing|general dynamics|northrop|leidos|booz allen|saic|caci|"
                          r"l3harris|bae systems|honeywell|huntington ingalls)\b", re.I)
JOINT_VENTURE = re.compile(r"\b(jv|j\.v\.|joint venture)\b|\w/\w", re.I)


def query(state: str, days: int, min_amount: float, today: datetime.date) -> dict:
    return {
        "filters": {
            "award_type_codes": ["A", "B", "C", "D"],  # contracts only, no grants or loans
            "time_period": [{"start_date": str(today - datetime.timedelta(days=days)), "end_date": str(today),
                             "date_type": "new_awards_only"}],
            "recipient_type_names": ["small_business"],
            "recipient_locations": [{"country": "USA", "state": state}],
            "award_amounts": [{"lower_bound": min_amount}],
        },
        "fields": FIELDS, "sort": "Base Obligation Date", "order": "desc", "limit": 100, "page": 1,
    }


def _post(body: dict) -> list[dict]:
    req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    for attempt in range(4):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=90).read()).get("results", [])
        except Exception:  # noqa: BLE001 - the API is slow and occasionally 500s; back off and retry
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return []


def parse(state: str, results: list[dict], today: datetime.date) -> list[Signal]:
    """API rows -> signals. The award date is Base Obligation Date: Start Date can be in the future."""
    out, seen = [], set()
    for r in results:
        name = r.get("Recipient Name") or ""
        naics = r.get("NAICS") or {}
        code = str(naics.get("code") if isinstance(naics, dict) else naics or "")
        date = (r.get("Base Obligation Date") or "")[:10]
        amount = float(r.get("Award Amount") or 0)
        if not date or date > str(today) or amount <= 0:
            continue
        if EXCLUDE_NAICS.match(code) or EXCLUDE_NAME.search(name) or LARGE_PRIMES.search(name) \
                or JOINT_VENTURE.search(name) or name in seen:
            continue
        seen.add(name)  # one signal per winner, so a state's picks aren't all the same company
        place, noun, amt = speak.state_word(state), speak.naics_noun(code), speak.amount_spoken(amount)
        agency = speak.agency_spoken(r.get("Awarding Agency"), r.get("Awarding Sub Agency"))
        line = f"{speak.article(place)} {place} {noun} just landed {speak.article(amt)} {amt} job with {agency}"
        if not speak.is_safe(line):
            continue
        out.append(Signal(
            source="usaspending", region=state, date=date, kind="contract_award", line=line,
            url=f"https://www.usaspending.gov/award/{r.get('generated_internal_id', '')}",
            facts={"recipient": name, "amount": amount, "naics": code, "agency": r.get("Awarding Agency"),
                   "sub_agency": r.get("Awarding Sub Agency"), "award_id": r.get("Award ID")},
        ))
    return out


def pull(states: list[str], days: int = 30, min_amount: float = 1_000_000,
         today: datetime.date | None = None, log=print) -> list[Signal]:
    today = today or datetime.date.today()
    signals = []
    for st in states:
        found = parse(st, _post(query(st, days, min_amount, today)), today)
        if not found and days < 90:  # quiet state: widen the window once rather than return nothing
            found = parse(st, _post(query(st, 90, min_amount, today)), today)
        log(f"  {st}: {len(found)} awards")
        signals += found
    return signals
