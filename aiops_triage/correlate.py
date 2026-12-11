"""Reduce event noise and group related events into incidents.

Steps:
  1. Deduplicate: repeated identical events (same device, type, state, object)
     within a short window are collapsed into one, with a repeat count.
  2. Correlate: events close in time on devices that share a dependency path
     (per the topology) belong to the same incident.
  3. Rank root cause: in each incident, the failure on the most upstream
     device, at the lowest network layer, earliest in time, is the probable
     root cause. Everything else is treated as a symptom.
  4. Flag change overlap: incidents that touch a device inside an approved
     change window are marked "possibly change-related".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from .parser import Event
from .topology import Change, Topology

FAILURE_STATES = {"down", "change", "high"}

# Lower layer = more likely to be the cause than the symptom.
LAYER_RANK = {"optical_los": 0, "link": 1, "ospf": 2, "bgp": 2, "ha_failover": 3, "lb_member": 4, "cpu_high": 5}


@dataclass
class Incident:
    id: str
    events: list[Event] = field(default_factory=list)
    repeats: dict[int, int] = field(default_factory=dict)  # id(event) -> duplicates folded in
    root_cause: Event | None = None
    related_changes: list[Change] = field(default_factory=list)

    @property
    def start(self):
        return self.events[0].ts

    @property
    def end(self):
        return self.events[-1].ts

    @property
    def devices(self) -> list[str]:
        return sorted({e.host for e in self.events})

    @property
    def raw_count(self) -> int:
        return len(self.events) + sum(self.repeats.values())

    @property
    def severity(self) -> str:
        top = max((e.severity for e in self.events if e.state in FAILURE_STATES), default=1)
        breadth = len(self.devices)
        if top >= 5 or (top >= 4 and breadth >= 4):
            return "P1"
        if top >= 4 or breadth >= 3:
            return "P2"
        if top >= 3:
            return "P3"
        return "P4"

    @property
    def resolved(self) -> bool:
        """True if the root-cause object later reported back up."""
        rc = self.root_cause
        if rc is None:
            return False
        return any(e.host == rc.host and e.obj == rc.obj and e.state == "up" and e.ts > rc.ts
                   for e in self.events)


def deduplicate(events: list[Event], window: timedelta) -> tuple[list[Event], dict[int, int]]:
    kept: list[Event] = []
    last_seen: dict[tuple, Event] = {}
    repeats: dict[int, int] = {}
    for ev in events:
        prev = last_seen.get(ev.key)
        if prev is not None and ev.ts - prev.ts <= window:
            repeats[id(prev)] = repeats.get(id(prev), 0) + 1
            continue
        kept.append(ev)
        last_seen[ev.key] = ev
    return kept, repeats


def correlate(events: list[Event], topo: Topology, changes: list[Change] | None = None,
              window: timedelta = timedelta(minutes=5),
              dedup_window: timedelta = timedelta(minutes=10)) -> list[Incident]:
    # Access-layer problems usually affect few users: lower their weight.
    for ev in events:
        if topo.info(ev.host).role == "access-switch":
            ev.severity = max(1, ev.severity - 1)

    events, repeats = deduplicate(events, dedup_window)
    incidents: list[Incident] = []

    for ev in events:
        target = None
        if ev.state == "up":
            # A recovery belongs to the incident where that object failed, however long ago.
            for inc in reversed(incidents):
                if any(e.host == ev.host and e.obj == ev.obj and e.state != "up" for e in inc.events):
                    target = inc
                    break
        for inc in ([] if target else reversed(incidents)):
            if ev.ts - inc.end > window:
                continue
            if any(topo.related(ev.host, d) for d in inc.devices):
                target = inc
                break
        if target is None:
            target = Incident(id=f"INC-{len(incidents) + 1:03d}")
            incidents.append(target)
        target.events.append(ev)
        if id(ev) in repeats:
            target.repeats[id(ev)] = repeats[id(ev)]

    for inc in incidents:
        failures = [e for e in inc.events if e.state in FAILURE_STATES]
        if failures:
            inc.root_cause = min(
                failures, key=lambda e: (topo.depth(e.host), LAYER_RANK.get(e.event_type, 9), e.ts))
        for ch in changes or []:
            if set(ch.devices) & set(inc.devices) and ch.start <= inc.end and inc.start <= ch.end:
                inc.related_changes.append(ch)

    return incidents
