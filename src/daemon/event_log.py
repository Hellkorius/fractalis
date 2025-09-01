from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Optional


@dataclass
class Event:
    ts: str
    kind: str
    data: Dict[str, Any]


class EventLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, kind: str, data: Dict[str, Any]) -> None:
        evt = Event(ts=datetime.utcnow().isoformat(), kind=kind, data=data)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(evt), ensure_ascii=False) + "\n")

    def read(self) -> Iterable[Event]:
        if not self.path.exists():
            return []
        events = []
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                try:
                    obj = json.loads(line)
                    events.append(Event(ts=obj.get("ts", ""), kind=obj.get("kind", ""), data=obj.get("data", {})))
                except Exception:
                    continue
        return events

