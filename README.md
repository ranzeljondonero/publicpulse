![PublicPulse: buying signals from public government data, turned into lines you can actually send. Pull public data, filter the noise, write the line, match to leads. Example lines: an Ohio roofer just landed a 1.4M job with the Army Corps; a carrier near Dallas just went from 4 to 9 trucks; 3 care homes registered around Leeds in the last three months. Results: federal contracts for 49 states plus DC, 549 Ohio trucking carriers growing.](assets/banner.png)

# PublicPulse

**Buying signals from public government data, turned into lines you can actually send.**

PublicPulse pulls fresh, checkable events from free government APIs (federal contract awards, trucking fleet growth, newly registered care homes) and turns each one into a short, spoken, spam-safe line for a cold email. Then it matches those lines to your lead list by region.

![tests](https://github.com/ranzeljondonero/publicpulse/actions/workflows/tests.yml/badge.svg)

```
USAspending / FMCSA / CQC ─► filter the noise ─► spoken line, no $ and no names ─► match leads by region ─► fallback if nothing fresh
```

| Source | Event | Line it writes |
|---|---|---|
| **USAspending.gov** | A small business won a 1M+ federal contract | *an Ohio roofer just landed a 1.4M job with the Army Corps* |
| **FMCSA census** | A trucking company added trucks since last month | *a carrier near Dallas just went from 4 to 9 trucks* |
| **CQC register** (UK) | Care homes registered in a council area | *3 care homes registered around Leeds in the last three months* |

## Why I built this

Cold email works when the first line proves you know something real and recent about the reader's world. "Saw a Texas roofer just landed a 1.4M job with the Army Corps" beats "I help businesses like yours grow", and it's true, public and checkable.

The data is free, but it's raw. Agency names like `DEPARTMENT OF THE ARMY / U.S. ARMY CORPS OF ENGINEERS`, amounts with `$` signs that trip spam filters, banks and defence primes tagged as "small business", and trucking "growth" that is really a company catching up on paperwork. I wrote a puller for each campaign that needed one. PublicPulse is those pullers, cleaned up into one tool with the same rules everywhere.

## Results

- **Federal contract winners:** a fresh pick of real awards for 49 states plus DC, matched to 5,837 contacts, three picks per state rotated across companies.
- **Trucking fleet growth:** a live pull for Ohio alone found **549 carriers that added trucks** in the four weeks after the latest census snapshot, after filtering out paperwork catch-ups, +1 truck changes and national fleets.

## What it gets right

- **No company names in the line.** The event is real and linked in the output, but the email says "a Texas roofer", not the winner's name. You're not making claims about a business you don't work with.
- **Spam-safe by construction.** No `$`, and no spam-trigger words, which includes "new". That's why New York is said as "NY" and care homes are "registered", not "new".
- **Said like a person.** `U.S. Army Corps of Engineers` becomes "the Army Corps", NAICS `238160` becomes "roofer", `11,200,000` becomes "11M", and the a/an goes by sound ("an 8.8M job", "an NY builder").
- **Filters the noise:**
  - USAspending: drops banks, universities, hospitals, non-profits, large defence primes, joint ventures, future-dated awards, and repeat winners within a state.
  - FMCSA: drops national fleets, +1 truck changes and 5x jumps that are filing catch-ups.
  - CQC: skips dormant and non-care-home locations, and counts dual-registered homes once.
- **Fresh or nothing.** Signals older than 45 days are dropped at match time, so re-pull before each send week.
- **Rotation.** Each region keeps its top 3 signals, and each company gets one by a stable hash, so 300 Texas leads don't all get the same line and reruns give the same answer.
- **Never blank.** A region with no fresh signal gets a general fallback line, tagged `low` confidence.

## Try it (no keys, no network)

```bash
git clone https://github.com/ranzeljondonero/publicpulse && cd publicpulse
pip install -e .
python -m publicpulse demo
```

The demo parses saved API responses in the real response format, with fictional companies:

```
USAspending: 7 contract-award signals
  [TX] 2026-10-14  a Texas roofer just landed a 1.4M job with the Army Corps
  [OH] 2026-10-16  an Ohio excavation contractor just landed an 11M job with the Army Corps
  [NY] 2026-10-11  an NY electrical contractor just landed a 2.6M job with GSA

FMCSA: 3 fleet signals (from 6 filings)
  [TX] 2026-10-12  a carrier near Dallas just went from 4 to 9 trucks

Matching contract awards to a lead list by state:
  Dana     TX           [high] Saw a Texas roofer just landed a 1.4M job with the Army Corps.
  Lena     ohio         [high] Saw an Ohio IT firm just landed a 1.1M job with Homeland Security.
  Carla    FL           [low ] Saw a small business near you just landed a 1M+ federal job.
```

## Real runs

All three sources are free. USAspending and FMCSA need no key at all.

```bash
publicpulse pull usaspending --states TX,OH,FL --days 30      # -> signals/usaspending.json
publicpulse pull fmcsa --states TX,OH                          # -> signals/fmcsa.json
publicpulse pull cqc --file HSCA_Active_Locations.csv          # CQC's monthly open-data file

publicpulse match signals/usaspending.json leads.csv --region-col State
# -> leads_signals.csv with signalLine, signalDate, signalSource, signalUrl, signalConfidence
```

Every signal keeps its source URL and the raw facts (recipient, amount, DOT number, CQC location IDs), so any line can be checked before it's sent.

## Project layout

```
publicpulse/
  sources/usaspending.py   federal awards: query, exclusions, spoken line
  sources/fmcsa.py         fleet growth: snapshot detection, live vs prior census diff
  sources/cqc.py           care homes registered per council, dual registrations counted once
  speak.py                 states, agencies, NAICS trades, amounts, a/an, spam checks
  match.py                 freshness, per-region rotation, fallbacks
  signal.py                the Signal record and its JSON file
examples/                  saved responses with fictional companies, used by the demo and tests
tests/                     24 tests, run in CI
```

No dependencies beyond the Python standard library.

## Part of

- **[ColdStack](https://github.com/ranzeljondonero/coldstack)**: its signal-to-offer skill picks the signal; PublicPulse pulls it.
- **[DeepFill](https://github.com/ranzeljondonero/deepfill)**: fills the rest of the personalisation from each company's website.

## License

MIT
