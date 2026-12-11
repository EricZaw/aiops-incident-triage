"""Turn raw syslog lines from different vendors into normalised events."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

# Line format: "<ISO-8601 timestamp> <hostname> <message>"
LINE_RE = re.compile(r"^(?P<ts>\S+)\s+(?P<host>\S+)\s+(?P<msg>.+)$")

# Each pattern: (event_type, state, base_severity 1-5, regex). First match wins.
# Severity: 5 = critical (service down), 1 = informational.
PATTERNS: list[tuple[str, str, int, re.Pattern]] = [
    ("optical_los", "down", 5, re.compile(r"ALARM: LOS .*?(?P<obj>port \S+)", re.IGNORECASE)),
    ("optical_los", "up", 1, re.compile(r"CLEAR: LOS .*?(?P<obj>port \S+)", re.IGNORECASE)),
    ("link", "down", 4, re.compile(r"%LINK-\d-UPDOWN: Interface (?P<obj>\S+), changed state to down")),
    ("link", "up", 1, re.compile(r"%LINK-\d-UPDOWN: Interface (?P<obj>\S+), changed state to up")),
    ("bgp", "down", 5, re.compile(r"%BGP-\d-ADJCHANGE: neighbor (?P<obj>\S+) Down")),
    ("bgp", "up", 1, re.compile(r"%BGP-\d-ADJCHANGE: neighbor (?P<obj>\S+) Up")),
    ("ospf", "down", 4, re.compile(r"%OSPF-\d-ADJCHG: .*Nbr (?P<obj>\S+) on \S+ from FULL to DOWN")),
    ("ha_failover", "change", 4, re.compile(r"HA Group \d+: Moved from state (?P<obj>Active to state \S+)")),
    ("lb_member", "down", 3, re.compile(r"Pool \S+ member (?P<obj>\S+) monitor status down")),
    ("lb_member", "up", 1, re.compile(r"Pool \S+ member (?P<obj>\S+) monitor status up")),
    ("cpu_high", "high", 3, re.compile(r"(?P<obj>dataplane|management) cpu (?:utilization )?high", re.IGNORECASE)),
]


@dataclass
class Event:
    ts: datetime
    host: str
    event_type: str
    state: str
    obj: str
    severity: int
    raw: str
    tags: list[str] = field(default_factory=list)

    @property
    def key(self) -> tuple[str, str, str, str]:
        """Identity used to spot repeated (duplicate) events."""
        return (self.host, self.event_type, self.state, self.obj)


def parse_line(line: str) -> Event | None:
    m = LINE_RE.match(line.strip())
    if not m:
        return None
    try:
        ts = datetime.fromisoformat(m["ts"])
    except ValueError:
        return None
    msg = m["msg"]
    for event_type, state, sev, rx in PATTERNS:
        pm = rx.search(msg)
        if pm:
            return Event(ts, m["host"], event_type, state, pm["obj"], sev, line.strip())
    return None  # unrecognised lines are ignored, and counted by the caller


def parse_lines(lines) -> tuple[list[Event], int]:
    """Return (events sorted by time, number of unrecognised lines)."""
    events, skipped = [], 0
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        ev = parse_line(line)
        if ev is None:
            skipped += 1
        else:
            events.append(ev)
    events.sort(key=lambda e: e.ts)
    return events, skipped
