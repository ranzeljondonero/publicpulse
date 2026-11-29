"""New care homes in England, from the CQC's public register of active locations.

Download "HSCA Active Locations" from https://www.cqc.org.uk/about-us/transparency/using-cqc-data
(open data, monthly), save the main sheet as CSV, then point PublicPulse at it.

Signal: "3 care homes registered around Leeds in the last three months"
Who cares: anyone selling to care homes or their suppliers: agencies, staffing, catering, cleaning, laundry, training.
"""
from __future__ import annotations

import csv
import datetime
from collections import defaultdict

from .. import speak
from ..signal import Signal

WINDOW_WORDS = {1: "in the last month", 3: "in the last three months", 6: "in the last six months"}


def area_key(name: str) -> str:
    """'City of Leeds' / 'Leeds ' -> 'leeds'. Used to match leads to councils."""
    n = (name or "").lower().replace("&", "and")
    for junk in ("city of ", "royal borough of ", "london borough of ", "county of ", " city council", " council"):
        n = n.replace(junk, "")
    return " ".join(n.split())


def parse(rows: list[dict], months: int = 3, today: datetime.date | None = None) -> list[Signal]:
    today = today or datetime.date.today()
    start = today - datetime.timedelta(days=round(months * 30.4))
    by_area = defaultdict(list)
    for r in rows:
        if r.get("Care home?") != "Y" or r.get("Dormant (Y/N)") == "Y":
            continue
        # dual-registered homes appear twice: count only the primary record
        primary = r.get("Primary ID (Dual registration locations)")
        if r.get("Location Dual Registered") == "Y" and primary not in ("", r.get("Location ID")):
            continue
        began = (r.get("Location HSCA start date") or "")[:10]
        try:
            d = datetime.date.fromisoformat(began)
        except ValueError:
            continue
        if start <= d <= today:
            by_area[r.get("Location Local Authority") or ""].append(r)

    words = WINDOW_WORDS.get(months, f"in the last {months} months")
    out = []
    for council, homes in by_area.items():
        if not council:
            continue
        n = len(homes)
        nursing = sum(1 for h in homes if h.get("Service type - Care home service with nursing") == "Y")
        place = council.replace("City of ", "").strip()
        # no "new": it's a spam-trigger word, and "registered" says the same thing
        count = "a care home" if n == 1 else f"{n} care homes"
        line = f"{count} registered around {place} {words}"
        if not speak.is_safe(line):
            continue
        out.append(Signal(
            source="cqc", region=area_key(council), date=str(today), kind="new_care_homes", line=line,
            url="https://www.cqc.org.uk/about-us/transparency/using-cqc-data",
            facts={"council": council, "count": n, "nursing": nursing, "months": months,
                   "beds": sum(int(h.get("Care homes beds") or 0) for h in homes),
                   "location_ids": [h.get("Location ID") for h in homes][:20]},
        ))
    return sorted(out, key=lambda s: -s.facts["count"])


def pull(csv_path: str, months: int = 3, log=print) -> list[Signal]:
    with open(csv_path, encoding="utf-8-sig", errors="replace") as f:
        rows = list(csv.DictReader(f))
    signals = parse(rows, months)
    log(f"  {len(rows)} locations read, {len(signals)} councils with new care homes")
    return signals
