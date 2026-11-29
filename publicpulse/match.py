"""Join signals to a lead list by region.

Rules (each one learned on a real send):
- Only fresh signals: older than max_age days and they're dropped. Re-pull before every send week.
- Rotate: each region keeps its top N picks, and each company gets one by a stable hash of its domain,
  so 300 leads in Texas don't all get the same line, and reruns give the same answer.
- Always a fallback: no signal for a region means a general line, tagged low confidence. Never a blank.
"""
from __future__ import annotations

import csv
import datetime
import hashlib
from collections import Counter, defaultdict
from pathlib import Path

from . import speak
from .signal import Signal
from .sources.cqc import area_key

FALLBACKS = {
    "usaspending": "a small business near you just landed a 1M+ federal job",
    "fmcsa": "carriers near you are adding trucks this month",
    "cqc": "care homes are still registering around you",
}
NEW_COLS = ["signalLine", "signalDate", "signalSource", "signalUrl", "signalConfidence"]


def region_of(value: str, source: str) -> str:
    return area_key(value) if source == "cqc" else speak.state_code(value)


def _pick(options: list[Signal], company_key: str) -> Signal:
    h = int(hashlib.sha1(company_key.encode()).hexdigest(), 16)
    return options[h % len(options)]


def match(signals: list[Signal], leads_csv: str | Path, out_csv: str | Path, region_col: str,
          company_col: str = "Company URL", max_age: int = 45, picks: int = 3, fallback: str | None = None,
          today: datetime.date | None = None, log=print) -> Path:
    today = today or datetime.date.today()
    source = signals[0].source if signals else "usaspending"
    fallback = fallback or FALLBACKS.get(source, "businesses near you are growing")

    fresh = [s for s in signals if s.age_days(today) <= max_age]
    stale = len(signals) - len(fresh)
    by_region = defaultdict(list)
    for s in sorted(fresh, key=lambda s: s.date, reverse=True):
        if len(by_region[s.region]) < picks:
            by_region[s.region].append(s)

    with open(leads_csv, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if rows and region_col not in rows[0]:
        raise KeyError(f"column {region_col!r} not in leads file; columns are {list(rows[0])}")

    out, used = [], Counter()
    for r in rows:
        region = region_of(r.get(region_col, ""), source)
        options = by_region.get(region)
        if options:
            company = (r.get(company_col) or r.get("Email", "@").split("@")[-1] or region).lower()
            s = _pick(options, company)
            used[s.line] += 1
            extra = {"signalLine": s.line, "signalDate": s.date, "signalSource": s.source, "signalUrl": s.url,
                     "signalConfidence": "high"}
        else:
            extra = {"signalLine": fallback, "signalDate": "", "signalSource": "fallback", "signalUrl": "",
                     "signalConfidence": "low"}
        out.append({**r, **extra})

    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    cols = [c for c in (rows[0].keys() if rows else []) if c not in NEW_COLS] + NEW_COLS
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(out)

    hit = sum(1 for r in out if r["signalConfidence"] == "high")
    log(f"{len(out)} leads: {hit} matched to a live signal, {len(out) - hit} on the fallback line")
    log(f"{len(fresh)} fresh signals in {len(by_region)} regions ({stale} older than {max_age} days dropped)")
    if used:
        line, n = used.most_common(1)[0]
        log(f"most used line ({n}x): {line}")
    log(f"wrote {out_csv}")
    return out_csv
