"""Trucking fleet growth from the FMCSA motor carrier census on data.transportation.gov (free, no key).

The trick: the census has a live dataset and a monthly snapshot. Carriers that filed an update since the
snapshot and now report more power units than they did in it have added trucks.

Signals: "a carrier near Dallas just went from 4 to 9 trucks"
         "a carrier near Columbus just started up with 5 trucks"
Who cares: truck and trailer finance, insurance, fuel cards, dispatch software, driver staffing, repair shops.
"""
from __future__ import annotations

import datetime
import json
import time
import urllib.parse
import urllib.request

from .. import speak
from ..signal import Signal

LIVE = "https://data.transportation.gov/resource/az4n-8mr2.json"
PRIOR = "https://data.transportation.gov/resource/kjg3-diqy.json"
MAX_FLEET = 100  # above this it's a national fleet, not a growing small carrier


def _soql(url: str, params: dict) -> list[dict]:
    q = urllib.parse.urlencode(params)
    for attempt in range(4):
        try:
            return json.loads(urllib.request.urlopen(f"{url}?{q}", timeout=120).read())
        except Exception:  # noqa: BLE001
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    return []


def _int(v) -> int:
    try:
        return int(float(v or 0))
    except ValueError:
        return 0


def classify(power_units: int, before: int | None, added_after_cut: bool) -> str:
    """'growth' | 'new' | ''. Filters out what isn't a real fleet change."""
    if power_units > MAX_FLEET:
        return ""
    if before is not None and before >= 1 and power_units >= before + 2:  # +1 truck isn't worth mentioning
        # 5x+ and 20+ trucks in a month is almost always a paperwork catch-up, not a purchase
        if power_units >= 5 * before and power_units - before >= 20:
            return ""
        return "growth"
    if before is None and added_after_cut and power_units >= 3:
        return "new"
    return ""


def parse(live: list[dict], prior_units: dict[str, int], cut: str) -> list[Signal]:
    """live rows + {dot_number: power units in the snapshot} + snapshot date (YYYYMMDD) -> signals."""
    out = []
    for r in live:
        st = r.get("phy_state")
        if st not in speak.STATES:
            continue
        pu = _int(r.get("power_units"))
        before = prior_units.get(r.get("dot_number"))
        kind = classify(pu, before, (r.get("add_date") or "") > cut)
        if not kind:
            continue
        city = (r.get("phy_city") or "").title().strip()
        near = f"near {city}" if city else f"in {speak.state_word(st)}"
        if kind == "growth":
            line = f"a carrier {near} just went from {before} to {pu} trucks"
        else:
            line = f"a carrier {near} just started up with {pu} trucks"
        if not speak.is_safe(line):
            continue
        filed = r.get("mcs150_date") or ""
        date = f"{filed[:4]}-{filed[4:6]}-{filed[6:8]}" if len(filed) >= 8 else ""
        out.append(Signal(
            source="fmcsa", region=st, date=date, kind="fleet_growth" if kind == "growth" else "new_carrier",
            line=line, url=f"https://safer.fmcsa.dot.gov/query.asp?searchtype=ANY&query_type=queryCarrierSnapshot"
                           f"&query_param=USDOT&query_string={r.get('dot_number')}",
            facts={"dot": r.get("dot_number"), "carrier": r.get("legal_name"), "city": city,
                   "before": before, "after": pu},
        ))
    return out


def snapshot_date(today: datetime.date | None = None) -> datetime.date | None:
    """When was the monthly snapshot cut? The latest filing date with real volume in it."""
    today = today or datetime.date.today()
    for back in range(75):
        d = today - datetime.timedelta(days=back)
        tag = d.strftime("%d-%b-%y").upper()
        n = _int(_soql(PRIOR, {"$select": "count(*) as n", "$where": f"mcs150_date = '{tag}'"})[0]["n"])
        if n > 20:
            return d
    return None


def pull(states: list[str] | None = None, log=print) -> list[Signal]:
    cut = snapshot_date()
    if not cut:
        raise RuntimeError("couldn't find the FMCSA snapshot date")
    cut_s = cut.strftime("%Y%m%d")
    where = f"status_code='A' AND phy_country='US' AND mcs150_date > '{cut_s}' AND power_units IS NOT NULL"
    if states:
        where += " AND phy_state in (" + ",".join(f"'{s}'" for s in states) + ")"
    live, offset = [], 0
    while True:
        page = _soql(LIVE, {"$select": "dot_number,legal_name,phy_city,phy_state,power_units,add_date,mcs150_date",
                            "$where": where, "$limit": 50000, "$offset": offset, "$order": "dot_number"})
        live += page
        offset += 50000
        if len(page) < 50000:
            break
    log(f"  snapshot {cut}: {len(live)} carriers filed since")
    prior = {}
    dots = [r["dot_number"] for r in live]
    for i in range(0, len(dots), 400):
        chunk = ",".join(f"'{d}'" for d in dots[i:i + 400])
        for r in _soql(PRIOR, {"$select": "dot_number,nbr_power_unit", "$where": f"dot_number in ({chunk})",
                               "$limit": 5000}):
            prior[r["dot_number"]] = _int(r.get("nbr_power_unit"))
    return parse(live, prior, cut_s)
