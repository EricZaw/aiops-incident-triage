"""Drafts for the people around the incident bridge.

* P1 stakeholder update (for management and business, every 30 minutes)
* MAS TRM incident notification draft (Notice on Technology Risk Management:
  notify MAS as soon as possible, not later than 1 hour after discovering a
  "relevant incident")
* Root cause and impact analysis report outline (due within 14 days, or a
  longer period MAS allows), with the sections the Notice lists.

These are DRAFTS for a human to review. Whether an incident is a "relevant
incident" (severe and widespread impact on operations, or material impact on
service to customers) is a judgement the financial institution makes; this
code only flags it for that decision.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .scenario import Scenario

SGT = timezone(timedelta(hours=8))

DISCLAIMER = ("DRAFT generated with AI assistance for human review. Not sent anywhere. Facts must be confirmed by "
              "the incident manager before use.")


def services_affected(scenario: Scenario, diagnosis: dict) -> list[str]:
    topo = scenario.topology
    root = diagnosis.get("root_cause_device")
    devs = {root} | set(diagnosis.get("symptom_devices") or [])
    if root in topo.devices:
        devs |= {n for n in topo.devices if root in topo.ancestors(n)}
    return sorted({topo.info(d).service for d in devs if topo.info(d).service})


def stakeholder_update(scenario: Scenario, diagnosis: dict, now: datetime | None = None) -> str:
    now = now or scenario.discovered_at or datetime.now(SGT)
    nxt = now + timedelta(minutes=30)
    svc = services_affected(scenario, diagnosis)
    return "\n".join([
        f"**P1 update: {now:%H:%M} SGT**  _(next update by {nxt:%H:%M})_",
        "",
        f"- **What is happening:** {diagnosis.get('summary', '').strip()}",
        f"- **Impact:** {diagnosis.get('impact', '').strip()}",
        f"- **Services affected:** {', '.join(svc) if svc else 'being confirmed'}",
        (f"- **Probable cause:** {diagnosis.get('fault_type', '').replace('_', ' ')} on "
         f"{diagnosis.get('root_cause_device')} (confidence: {diagnosis.get('confidence')})"),
        "- **Actions in progress:** " + "; ".join(diagnosis.get("next_checks") or ["investigation continuing"]),
        "",
        f"_{DISCLAIMER}_",
    ])


def mas_notification_draft(scenario: Scenario, diagnosis: dict) -> str:
    disc = scenario.discovered_at
    deadline = f"{disc + timedelta(hours=1):%Y-%m-%d %H:%M} SGT" if disc else "1 hour after discovery"
    rca_due = f"{disc + timedelta(days=14):%Y-%m-%d}" if disc else "14 days after discovery"
    return "\n".join([
        "### MAS incident notification: draft",
        "",
        "| Field | Draft |",
        "|---|---|",
        f"| Discovered | {disc:%Y-%m-%d %H:%M} SGT |" if disc else "| Discovered | to confirm |",
        f"| Notification due | **as soon as possible, not later than {deadline}** (if assessed as a relevant incident) |",
        ("| Relevant incident? | **Decision required:** severe and widespread impact on operations, or material "
         "impact on service to customers? |"),
        f"| Description | {diagnosis.get('summary', '').strip()} |",
        f"| Systems / services affected | {', '.join(services_affected(scenario, diagnosis)) or 'to confirm'} |",
        f"| Impact on operations and customers | {diagnosis.get('impact', '').strip()} |",
        f"| Suspected cause | {diagnosis.get('fault_type', '').replace('_', ' ')} at {diagnosis.get('root_cause_device')} |",
        "| Current status | to confirm (restoration actions and ETA) |",
        f"| Root cause and impact analysis report due | {rca_due} (or a longer period MAS allows) |",
        "",
        f"_{DISCLAIMER} Use the firm's official MAS incident reporting template and channel._",
    ])


def rca_report_outline(scenario: Scenario, diagnosis: dict) -> str:
    ev = ", ".join(diagnosis.get("evidence_ids") or [])
    return "\n".join([
        "### Root cause and impact analysis report: outline",
        "",
        "1. **Executive summary**: " + diagnosis.get("summary", "").strip(),
        (f"2. **Root cause analysis**: {diagnosis.get('fault_type', '').replace('_', ' ')} at "
         f"{diagnosis.get('root_cause_device')}. Supporting evidence: {ev}. _(Confirm with vendor/carrier reports.)_"),
        ("3. **Impact** on (i) compliance with applicable laws and regulations, (ii) operations, (iii) service to "
         "customers: ") + diagnosis.get("impact", "").strip(),
        "4. **Remedial measures** taken to address the root cause and consequences: _to complete_",
        "",
        f"_{DISCLAIMER}_",
    ])
