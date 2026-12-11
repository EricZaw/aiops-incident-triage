"""Render incidents as a Markdown report and as JSON (for ticketing tools)."""

from __future__ import annotations

from .correlate import Incident
from .topology import Topology


def to_dict(inc: Incident, topo: Topology, ai_text: str | None) -> dict:
    rc = inc.root_cause
    return {
        "id": inc.id,
        "severity": inc.severity,
        "start": inc.start.isoformat(),
        "end": inc.end.isoformat(),
        "devices": inc.devices,
        "sites": sorted({topo.info(d).site for d in inc.devices}),
        "raw_events": inc.raw_count,
        "events_after_dedup": len(inc.events),
        "root_cause": None if rc is None else {
            "device": rc.host, "type": rc.event_type, "object": rc.obj, "time": rc.ts.isoformat()},
        "resolved": inc.resolved,
        "related_changes": [c.id for c in inc.related_changes],
        "ai_summary": ai_text,
    }


def _status_word(inc: Incident) -> str:
    if inc.root_cause and inc.root_cause.state == "change":
        return "Check HA"
    return "Recovered" if inc.resolved else "Open"


def markdown(incidents: list[Incident], topo: Topology, summaries: dict[str, str],
             ai: dict[str, str | None], total_raw: int, skipped: int) -> str:
    total_after = sum(len(i.events) for i in incidents)
    out = [
        "# Incident Triage Report", "",
        f"- Raw events parsed: **{total_raw}** ({skipped} unrecognised lines skipped)",
        f"- After de-duplication: **{total_after}**",
        f"- Incidents: **{len(incidents)}**",
        f"- Noise reduction: **{(1 - len(incidents) / total_raw) * 100:.0f}%** (events to incidents)" if total_raw else "",
        "",
        "| Incident | Severity | Window | Devices | Probable root cause | Change? | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for inc in sorted(incidents, key=lambda i: (i.severity, i.start)):
        rc = inc.root_cause
        out.append(
            f"| {inc.id} | {inc.severity} | {inc.start:%H:%M}–{inc.end:%H:%M} | {len(inc.devices)} | "
            f"{f'{rc.host}: {rc.event_type} {rc.obj}' if rc else '-'} | "
            f"{', '.join(c.id for c in inc.related_changes) or '-'} | "
            f"{_status_word(inc)} |")

    for inc in sorted(incidents, key=lambda i: (i.severity, i.start)):
        out += ["", f"## {inc.id} ({inc.severity})", "", summaries[inc.id]]
        if ai.get(inc.id):
            out += ["", "#### AI-assisted analysis (advisory, verify before acting)", "", ai[inc.id]]
        out += ["", "<details><summary>Timeline</summary>", "", "```"]
        for e in inc.events:
            rep = inc.repeats.get(id(e), 0)
            out.append(e.raw + (f"   [+{rep} repeats]" if rep else ""))
        out += ["```", "</details>"]
    return "\n".join(x for x in out if x is not None) + "\n"
