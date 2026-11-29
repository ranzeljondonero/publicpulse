import csv
import datetime
import json
from pathlib import Path

import pytest

from publicpulse import match, signal, speak
from publicpulse.sources import cqc, fmcsa, usaspending

EX = Path(__file__).resolve().parent.parent / "examples"
TODAY = datetime.date(2026, 10, 20)


# ----------------------------------------------------------------------------- speaking

@pytest.mark.parametrize("usd,said", [(1_420_000, "1.4M"), (1_000_000, "1M"), (8_800_000, "8.8M"),
                                      (11_200_000, "11M"), (450_000, "450K")])
def test_amount_spoken(usd, said):
    assert speak.amount_spoken(usd) == said


@pytest.mark.parametrize("word,art", [("Ohio", "an"), ("Texas", "a"), ("NY", "an"), ("DC", "a"),
                                      ("8.8M", "an"), ("11M", "an"), ("18M", "an"), ("1.4M", "a"), ("110M", "a")])
def test_article(word, art):
    assert speak.article(word) == art


def test_states_that_start_with_new_are_abbreviated():
    assert speak.state_word("NY") == "NY"          # "New" is a spam trigger
    assert speak.state_word("TX") == "Texas"
    assert speak.state_code("texas ") == "TX"
    assert speak.state_code("New York") == "NY"
    assert speak.state_code("Narnia") == ""


def test_agency_and_naics():
    assert speak.agency_spoken("Department of Defense", "U.S. Army Corps of Engineers") == "the Army Corps"
    assert speak.agency_spoken("Department of Veterans Affairs") == "the VA"
    assert speak.naics_noun("238160") == "roofer"
    assert speak.naics_noun("999999") == "business"


def test_spam_safety():
    assert not speak.is_safe("3 new care homes")
    assert not speak.is_safe("a 1.4M job worth $1.4M")
    assert speak.is_safe("an Ohio roofer just landed a 1.4M job with the Army Corps")


# ----------------------------------------------------------------------------- sources

def test_usaspending_filters_and_lines():
    raw = json.loads((EX / "usaspending_results.json").read_text())
    sigs = [s for st, rows in raw.items() for s in usaspending.parse(st, rows, TODAY)]
    recipients = {s.facts["recipient"] for s in sigs}
    assert "First Prairie Bank" not in recipients          # finance
    assert "Lockheed Martin Small Parts" not in recipients  # large prime
    assert "Harbor/Keel JV" not in recipients               # joint venture
    assert "Tomorrow Paving Corp" not in recipients         # dated after today
    assert sum(1 for s in sigs if s.facts["recipient"] == "Lone Ridge Roofing LLC") == 1  # one per winner
    for s in sigs:
        assert speak.is_safe(s.line)
        assert s.facts["recipient"].split()[0] not in s.line  # never names the company


def test_fmcsa_growth_rules():
    assert fmcsa.classify(9, 4, False) == "growth"
    assert fmcsa.classify(3, 2, False) == ""        # +1 truck isn't news
    assert fmcsa.classify(60, 2, False) == ""       # 30x jump = paperwork catch-up
    assert fmcsa.classify(450, 400, False) == ""    # national fleet
    assert fmcsa.classify(5, None, True) == "new"
    assert fmcsa.classify(2, None, True) == ""      # too small to be a real start-up fleet
    fm = json.loads((EX / "fmcsa_rows.json").read_text())
    lines = [s.line for s in fmcsa.parse(fm["live"], fm["prior"], fm["cut"])]
    assert "a carrier near Dallas just went from 4 to 9 trucks" in lines
    assert "a carrier near Columbus just started up with 5 trucks" in lines
    assert len(lines) == 3


def test_cqc_counts_each_home_once():
    with open(EX / "cqc_locations.csv", encoding="utf-8") as f:
        sigs = {s.region: s for s in cqc.parse(list(csv.DictReader(f)), 3, TODAY)}
    assert sigs["leeds"].facts["count"] == 3        # dual registration counted once
    assert sigs["leeds"].line == "3 care homes registered around Leeds in the last three months"
    assert sigs["bristol"].facts["count"] == 1      # old, dormant and non-care-home rows skipped
    assert sigs["bristol"].line.startswith("a care home registered")


# ----------------------------------------------------------------------------- matching

def _demo_signals():
    raw = json.loads((EX / "usaspending_results.json").read_text())
    return [s for st, rows in raw.items() for s in usaspending.parse(st, rows, TODAY)]


def test_match_fresh_rotation_and_fallback(tmp_path):
    out = match.match(_demo_signals(), EX / "leads.csv", tmp_path / "o.csv", region_col="State",
                      today=TODAY, log=lambda *_: None)
    with open(out, encoding="utf-8") as f:
        rows = {r["First Name"]: r for r in csv.DictReader(f)}
    assert rows["Mike"]["signalSource"] == "usaspending"     # "Texas" matched as TX
    assert rows["Lena"]["signalLine"].startswith("an Ohio")  # "ohio" matched as OH
    assert rows["Raj"]["signalLine"].startswith("an NY")
    assert rows["Carla"]["signalConfidence"] == "low"        # Florida's only award is stale
    assert rows["Owen"]["signalLine"] == match.FALLBACKS["usaspending"]
    assert all(r["signalLine"] for r in rows.values())       # never blank


def test_match_is_stable_across_runs(tmp_path):
    a = match.match(_demo_signals(), EX / "leads.csv", tmp_path / "a.csv", "State", today=TODAY, log=lambda *_: None)
    b = match.match(_demo_signals(), EX / "leads.csv", tmp_path / "b.csv", "State", today=TODAY, log=lambda *_: None)
    assert a.read_text() == b.read_text()


def test_missing_region_column_is_a_clear_error(tmp_path):
    with pytest.raises(KeyError, match="Region"):
        match.match(_demo_signals(), EX / "leads.csv", tmp_path / "x.csv", region_col="Region", log=lambda *_: None)


def test_signals_round_trip(tmp_path):
    sigs = _demo_signals()
    signal.save(sigs, tmp_path / "s.json")
    assert signal.load(tmp_path / "s.json") == sigs
