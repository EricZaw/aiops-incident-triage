"""Device topology and change calendar, loaded from YAML."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import yaml


@dataclass
class Device:
    name: str
    role: str
    site: str
    upstream: list[str]
    service: str = ""
    peers: list[str] = field(default_factory=list)  # e.g. the other member of an HA pair


@dataclass
class Change:
    id: str
    devices: list[str]
    start: datetime
    end: datetime
    summary: str


class Topology:
    def __init__(self, devices: dict[str, Device]):
        self.devices = devices

    @classmethod
    def load(cls, path: str) -> Topology:
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        devices = {
            d["name"]: Device(d["name"], d.get("role", ""), d.get("site", ""),
                              d.get("upstream", []) or [], d.get("service", ""),
                              d.get("peers", []) or [])
            for d in data.get("devices", [])
        }
        return cls(devices)

    def ancestors(self, name: str) -> set[str]:
        """All devices this device depends on, directly or indirectly."""
        seen, stack = set(), list(self.devices.get(name, Device(name, "", "", [])).upstream)
        while stack:
            d = stack.pop()
            if d not in seen:
                seen.add(d)
                stack.extend(self.devices.get(d, Device(d, "", "", [])).upstream)
        return seen

    def related(self, a: str, b: str) -> bool:
        """True if one device depends on the other, or they are peers (e.g. an HA pair)."""
        if a == b or a in self.ancestors(b) or b in self.ancestors(a):
            return True
        return b in self.info(a).peers or a in self.info(b).peers

    def depth(self, name: str) -> int:
        """Number of devices upstream; lower means closer to the root of the path."""
        return len(self.ancestors(name))

    def info(self, name: str) -> Device:
        return self.devices.get(name, Device(name, "unknown", "unknown", []))


def load_changes(path: str | None) -> list[Change]:
    if not path:
        return []
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return [
        Change(c["id"], c.get("devices", []), datetime.fromisoformat(str(c["start"])),
               datetime.fromisoformat(str(c["end"])), c.get("summary", ""))
        for c in data.get("changes", [])
    ]
