"""Check an AI diagnosis before anyone sees it.

An LLM can sound confident and still cite evidence that does not exist or
blame a device that is not in the network. These checks are code, not
prompts, so they cannot be talked around.
"""

from __future__ import annotations

from .scenario import FAULT_TYPES
from .tools import Toolbox


def verify(diagnosis: dict, toolbox: Toolbox) -> list[str]:
    problems: list[str] = []
    known = toolbox.known_evidence_ids()
    topo = toolbox.scenario.topology

    device = diagnosis.get("root_cause_device")
    if device not in topo.devices:
        problems.append(f"root_cause_device '{device}' is not in the topology")

    if diagnosis.get("fault_type") not in FAULT_TYPES:
        problems.append(f"fault_type '{diagnosis.get('fault_type')}' is not one of {FAULT_TYPES}")

    cited = diagnosis.get("evidence_ids") or []
    if not cited:
        problems.append("no evidence cited")
    missing = [e for e in cited if e not in known]
    if missing:
        problems.append(f"cited evidence that does not exist: {missing}")

    # At least one cited item must be about the root-cause device or one directly connected to it
    # (a silent device is only visible through its neighbours).
    related = {device} | set(topo.info(device).upstream) | {
        n for n, d in topo.devices.items() if device in d.upstream} | set(topo.info(device).peers)
    hosts = {r.id: r.host for r in toolbox.scenario.records}
    hosts.update({sid: s["device"] for sid, s in toolbox.show_results.items()})
    if cited and not missing and not any(hosts.get(e) in related for e in cited):
        problems.append(f"none of the cited evidence is from {device} or a directly connected device")

    for check in diagnosis.get("next_checks") or []:
        low = check.lower()
        if any(w in low for w in ("configure terminal", "conf t", "reload", "clear ip", "clear bgp", "no shut",
                                  "write mem", "commit")):
            problems.append(f"next_checks must be read-only, found: '{check}'")
    return problems
