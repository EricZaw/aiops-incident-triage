"""Incident summaries: a rule-based summary that always works, and an optional
LLM summary with guardrails suitable for a regulated environment.

Guardrails:
  * The LLM only sees the correlated evidence for one incident, after secrets
    are redacted (and, optionally, IP addresses masked).
  * It is told to use only that evidence and to suggest read-only checks.
  * Its output is advisory: it is labelled as AI-generated, never executed,
    and a human engineer decides what to do.
  * If no API key is set or the call fails, the rule-based summary is used.
"""

from __future__ import annotations

import os

from .correlate import Incident
from .guard import redact
from .topology import Topology

SYSTEM_PROMPT = """You are an assistant to a network operations engineer at a regulated bank.
You receive correlated syslog evidence for ONE incident.
Rules:
- Use only the evidence given. If something is not in the evidence, say it is unknown.
- Never invent device names, IPs, tickets or timings.
- Recommend only read-only diagnostic checks (show commands, provider status, monitoring).
  Never recommend configuration changes; a human decides on remediation.
Answer in Markdown with exactly these headings:
### Summary
### Probable root cause
### Impact
### Recommended next checks
### Confidence
Keep it under 200 words."""


def evidence(inc: Incident, topo: Topology, mask_ips: bool = False) -> str:
    lines = [
        f"Incident {inc.id}, severity {inc.severity}, {inc.start.isoformat()} to {inc.end.isoformat()}",
        f"Raw events: {inc.raw_count}, after de-duplication: {len(inc.events)}",
        f"Devices: {', '.join(f'{d} ({topo.info(d).role}, {topo.info(d).site})' for d in inc.devices)}",
    ]
    if inc.root_cause:
        rc = inc.root_cause
        lines.append(f"Probable root cause (topology + layer ranking): {rc.host} {rc.event_type} {rc.obj}")
    for ch in inc.related_changes:
        lines.append(f"Overlapping approved change: {ch.id} {ch.summary} ({ch.start} to {ch.end})")
    lines.append("Timeline:")
    for e in inc.events[:40]:
        rep = inc.repeats.get(id(e), 0)
        lines.append(f"  {e.raw}" + (f"  [repeated {rep}x]" if rep else ""))
    return redact("\n".join(lines), mask_ips)


def rule_based_summary(inc: Incident, topo: Topology) -> str:
    rc = inc.root_cause
    sites = sorted({topo.info(d).site for d in inc.devices})
    services = sorted({topo.info(d).service for d in inc.devices if topo.info(d).service})
    out = ["### Summary",
           (f"{inc.severity} incident across {len(inc.devices)} device(s) at {', '.join(sites)}: "
            f"{inc.raw_count} raw events reduced to {len(inc.events)}."),
           "### Probable root cause"]
    if rc:
        dev = topo.info(rc.host)
        out.append(f"`{rc.event_type}` on **{rc.host}** ({dev.role}, {dev.site}), object `{rc.obj}`, "
                   f"first seen {rc.ts.strftime('%H:%M:%S')}."
                   + (" The other events are on dependent or peer devices and are treated as symptoms."
                      if len(inc.devices) > 1 else ""))
    else:
        out.append("No failure event found; informational only.")
    if rc and inc.repeats.get(id(rc), 0) >= 3:
        out.append(f"**Flapping:** the root-cause object changed state {inc.repeats[id(rc)] + 1}+ times; "
                   "check the physical layer (cable, optic, port errors) before anything else.")
    if inc.related_changes:
        out.append("**Possibly change-related:** " + ", ".join(f"{c.id} ({c.summary})" for c in inc.related_changes))
    out += ["### Impact",
            f"Services affected: {', '.join(services) if services else 'not mapped in topology'}.",
            "### Status",
            _status(inc)]
    return "\n".join(out)


def _status(inc: Incident) -> str:
    if inc.root_cause and inc.root_cause.state == "change":
        return "State change, not an outage by itself: confirm the HA pair is healthy and in sync."
    return "Root-cause object has recovered." if inc.resolved else "No recovery seen yet for the root-cause object."


def llm_summary(inc: Incident, topo: Topology, mask_ips: bool = False, client=None) -> str | None:
    """Return an AI summary, or None if the LLM is not configured or fails."""
    if client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return None
        try:
            import anthropic
        except ImportError:
            return None
        client = anthropic.Anthropic()
    model = os.environ.get("AIOPS_MODEL", "claude-haiku-4-5-20251001")
    try:
        msg = client.messages.create(
            model=model,
            max_tokens=600,
            temperature=0,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": evidence(inc, topo, mask_ips)}],
        )
        return "".join(block.text for block in msg.content if getattr(block, "type", "") == "text").strip()
    except Exception as exc:  # noqa: BLE001 - network, auth or quota errors must never break triage
        return f"_AI summary unavailable ({type(exc).__name__}); using rule-based analysis._"
