"""PublicPulse command line.

    python -m publicpulse demo
    python -m publicpulse pull usaspending --states TX,OH,FL --days 30
    python -m publicpulse pull fmcsa --states TX,OH
    python -m publicpulse pull cqc --file HSCA_Active_Locations.csv --months 3
    python -m publicpulse match signals/usaspending.json leads.csv --region-col State
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import sys
from pathlib import Path

from . import match, signal
from .sources import cqc, fmcsa, usaspending

ROOT = Path(__file__).resolve().parent.parent


def _states(s: str | None) -> list[str]:
    return [x.strip().upper() for x in (s or "").split(",") if x.strip()]


def cmd_pull(a) -> int:
    print(f"pulling {a.source}...")
    if a.source == "usaspending":
        sigs = usaspending.pull(_states(a.states) or sorted(usaspending.speak.STATES), days=a.days,
                                min_amount=a.min_amount)
    elif a.source == "fmcsa":
        sigs = fmcsa.pull(_states(a.states) or None)
    else:
        if not a.file:
            print("cqc needs --file (the CQC 'HSCA Active Locations' CSV)")
            return 2
        sigs = cqc.pull(a.file, months=a.months)
    out = Path(a.out or f"signals/{a.source}.json")
    signal.save(sigs, out, {"source": a.source})
    print(f"{len(sigs)} signals -> {out}")
    for s in sigs[:5]:
        print(f"  [{s.region}] {s.date}  {s.line}")
    return 0


def cmd_match(a) -> int:
    sigs = signal.load(a.signals)
    out = a.out or str(Path(a.leads).with_name(Path(a.leads).stem + "_signals.csv"))
    match.match(sigs, a.leads, out, region_col=a.region_col, company_col=a.company_col,
                max_age=a.max_age, picks=a.picks, fallback=a.fallback)
    return 0


def cmd_demo(_a) -> int:
    """Offline: parse saved API responses for three fictional-but-realistic weeks, then match a lead list."""
    ex = ROOT / "examples"
    today = datetime.date(2026, 10, 20)  # the fixtures are frozen in time, so the demo is too
    out = ROOT / "out" / "demo"
    print("PublicPulse demo (offline, saved API responses with fictional companies)\n")

    raw = json.loads((ex / "usaspending_results.json").read_text())
    us = [s for st, rows in raw.items() for s in usaspending.parse(st, rows, today)]
    print(f"USAspending: {len(us)} contract-award signals")
    for s in us:
        print(f"  [{s.region}] {s.date}  {s.line}")

    fm = json.loads((ex / "fmcsa_rows.json").read_text())
    fleet = fmcsa.parse(fm["live"], fm["prior"], fm["cut"])
    print(f"\nFMCSA: {len(fleet)} fleet signals (from {len(fm['live'])} filings)")
    for s in fleet:
        print(f"  [{s.region}] {s.date}  {s.line}")

    with open(ex / "cqc_locations.csv", encoding="utf-8") as f:
        care = cqc.parse(list(csv.DictReader(f)), 3, today)
    print(f"\nCQC: {len(care)} area signals")
    for s in care:
        print(f"  [{s.region}] {s.line}")

    print("\nMatching contract awards to a lead list by state:\n")
    match.match(us, ex / "leads.csv", out / "leads_signals.csv", region_col="State", today=today)
    with open(out / "leads_signals.csv", encoding="utf-8") as f:
        demo_rows = list(csv.DictReader(f))
    for r in demo_rows:
        print(f"  {r['First Name']:8} {r['State']:12} [{r['signalConfidence']:4}] Saw {r['signalLine']}.")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="publicpulse", description="Buying signals from public government data.")
    sub = p.add_subparsers(dest="cmd", required=True)

    pl = sub.add_parser("pull", help="pull fresh signals from a source")
    pl.add_argument("source", choices=["usaspending", "fmcsa", "cqc"])
    pl.add_argument("--states", help="US state codes, e.g. TX,OH (default: all)")
    pl.add_argument("--days", type=int, default=30, help="usaspending: look-back window")
    pl.add_argument("--min-amount", type=float, default=1_000_000, help="usaspending: smallest award")
    pl.add_argument("--file", help="cqc: HSCA Active Locations CSV")
    pl.add_argument("--months", type=int, default=3, help="cqc: look-back window")
    pl.add_argument("--out")

    m = sub.add_parser("match", help="add a signal line to every lead")
    m.add_argument("signals")
    m.add_argument("leads")
    m.add_argument("--region-col", required=True, help="column holding the state or council")
    m.add_argument("--company-col", default="Company URL")
    m.add_argument("--max-age", type=int, default=45, help="drop signals older than this many days")
    m.add_argument("--picks", type=int, default=3, help="signals kept per region, rotated across companies")
    m.add_argument("--fallback", help="line used when a region has no fresh signal")
    m.add_argument("--out")

    sub.add_parser("demo", help="offline demo")
    a = p.parse_args(argv)
    return {"pull": cmd_pull, "match": cmd_match, "demo": cmd_demo}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
