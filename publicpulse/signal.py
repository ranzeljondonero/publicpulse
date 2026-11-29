"""A Signal is one public, checkable event, already turned into a line you can say in a cold email."""
from __future__ import annotations

import datetime
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Signal:
    source: str          # usaspending | fmcsa | cqc
    region: str          # matching key: US state code ("TX") or a UK area ("leeds")
    date: str            # ISO date of the event (or the end of the counting window)
    kind: str            # contract_award | fleet_growth | new_carrier | new_care_homes
    line: str            # spoken, spam-safe, no company names: "a Texas roofer just landed a 1.4M job with the VA"
    url: str = ""        # where anyone can check it
    facts: dict = field(default_factory=dict)

    def age_days(self, today: datetime.date | None = None) -> int:
        today = today or datetime.date.today()
        return (today - datetime.date.fromisoformat(self.date[:10])).days


def save(signals: list[Signal], path: str | Path, meta: dict | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"built": datetime.date.today().isoformat(), **(meta or {}), "signals": [asdict(s) for s in signals]}
    path.write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding="utf-8")


def load(path: str | Path) -> list[Signal]:
    body = json.loads(Path(path).read_text(encoding="utf-8"))
    return [Signal(**s) for s in body["signals"]]
