"""A scenario bundles everything the investigator can look at for one outage:
logs, change calendar, a snapshot of device "show" outputs, and (for the
benchmark) the ground-truth answer."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .parser import Event, parse_line
from .topology import Change, Topology

PACKAGE_DATA = Path(__file__).resolve().parents[1] / "data"

FAULT_TYPES = [
    "carrier_link_failure",
    "optical_failure",
    "routing_failure",
    "device_failure",
    "firewall_ha_failover",
    "change_induced",
    "lb_backend_failure",
    "access_port_flap",
    "resource_exhaustion",
]


@dataclass
class LogRecord:
    """One raw log line with a stable evidence ID. `event` is set if a rule parsed it."""
    id: str
    raw: str
    host: str
    ts: datetime | None
    event: Event | None


@dataclass
class Scenario:
    id: str
    title: str
    difficulty: str
    tags: list[str]
    topology: Topology
    records: list[LogRecord]
    changes: list[Change]
    device_state: dict[str, dict[str, str]]
    discovered_at: datetime | None
    truth: dict | None = None
    notes: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def events(self) -> list[Event]:
        return [r.event for r in self.records if r.event is not None]


def build_records(lines) -> list[LogRecord]:
    records = []
    for line in lines:
        line = line.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split(maxsplit=2)
        try:
            ts = datetime.fromisoformat(parts[0])
        except (ValueError, IndexError):
            ts = None
        host = parts[1] if len(parts) > 1 else "unknown"
        records.append(LogRecord("", line, host, ts, parse_line(line)))
    records.sort(key=lambda r: (r.ts is None, r.ts or datetime.min.replace(tzinfo=timezone.utc)))
    for i, r in enumerate(records, 1):
        r.id = f"E{i:04d}"
    return records


def _changes(items) -> list[Change]:
    return [
        Change(c["id"], c.get("devices", []), datetime.fromisoformat(str(c["start"])),
               datetime.fromisoformat(str(c["end"])), c.get("summary", ""))
        for c in items or []
    ]


def load_scenario(path: str | Path) -> Scenario:
    path = Path(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    topo_path = Path(data.get("topology", PACKAGE_DATA / "topology.yaml"))
    if not topo_path.is_absolute():
        topo_path = (path.parent / topo_path).resolve()
    disc = data.get("discovered_at")
    return Scenario(
        id=data["id"],
        title=data.get("title", data["id"]),
        difficulty=data.get("difficulty", "easy"),
        tags=data.get("tags", []),
        topology=Topology.load(str(topo_path)),
        records=build_records(str(data.get("logs", "")).splitlines()),
        changes=_changes(data.get("changes")),
        device_state=data.get("device_state", {}) or {},
        discovered_at=datetime.fromisoformat(str(disc)) if disc else None,
        truth=data.get("truth"),
        notes=data.get("notes", ""),
    )


def scenario_from_files(logs: str, topology: str, changes: str | None = None) -> Scenario:
    """Wrap plain v1-style inputs (log file, topology, change file) as a scenario."""
    with open(logs, encoding="utf-8") as fh:
        records = build_records(fh)
    chg = []
    if changes:
        with open(changes, encoding="utf-8") as fh:
            chg = _changes((yaml.safe_load(fh) or {}).get("changes"))
    first = next((r.ts for r in records if r.event is not None), None)
    return Scenario("adhoc", Path(logs).name, "unknown", [], Topology.load(topology), records, chg, {}, first)
