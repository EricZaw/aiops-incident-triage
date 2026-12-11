"""Benchmark: rules-only vs the AI investigator on labelled outage scenarios.

A case counts as correct only if BOTH the root-cause device and the fault
type match the ground truth. Results are written as a Markdown table and
JSON, with tool calls and token usage per case so cost can be judged.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from .correlate import correlate
from .knowledge import Knowledge
from .scenario import Scenario, load_scenario
from .tools import Toolbox

SCENARIO_DIR = Path(__file__).resolve().parents[1] / "scenarios"


def rules_predict(scenario: Scenario) -> dict:
    """Map the deterministic engine's top incident to a (device, fault_type) answer."""
    incidents = correlate(list(scenario.events), scenario.topology, scenario.changes)
    if not incidents:
        return {"root_cause_device": None, "fault_type": None, "evidence_ids": []}
    top = min(incidents, key=lambda i: (i.severity, i.start))
    rc = top.root_cause
    if rc is None:
        return {"root_cause_device": None, "fault_type": None, "evidence_ids": []}
    role = scenario.topology.info(rc.host).role
    fault = {
        "optical_los": "optical_failure",
        "bgp": "routing_failure",
        "ospf": "routing_failure",
        "ha_failover": "firewall_ha_failover",
        "lb_member": "lb_backend_failure",
        "cpu_high": "resource_exhaustion",
        "link": "access_port_flap" if role == "access-switch" else "carrier_link_failure",
    }.get(rc.event_type)
    if any(rc.host in c.devices for c in top.related_changes):
        fault = "change_induced"
    ev_id = next((r.id for r in scenario.records if r.event is rc), None)
    return {"root_cause_device": rc.host, "fault_type": fault, "evidence_ids": [ev_id] if ev_id else []}


def score(pred: dict, truth: dict) -> dict:
    dev = pred.get("root_cause_device") == truth["device"]
    ftype = pred.get("fault_type") == truth["fault_type"]
    return {"device_ok": dev, "fault_ok": ftype, "correct": dev and ftype}


def load_all(directory: Path = SCENARIO_DIR) -> list[Scenario]:
    return [load_scenario(p) for p in sorted(directory.glob("*.yaml"))]


def run(mode: str = "rules", investigator=None, directory: Path = SCENARIO_DIR, only: list[str] | None = None) -> list[dict]:
    knowledge = Knowledge.load()
    rows = []
    for sc in load_all(directory):
        if only and sc.id not in only:
            continue
        row = {"id": sc.id, "title": sc.title, "difficulty": sc.difficulty, "tags": sc.tags, "truth": sc.truth}
        if mode == "rules":
            pred = rules_predict(sc)
            row.update(pred=pred, **score(pred, sc.truth), tool_calls=0, input_tokens=0, output_tokens=0,
                       verified=None, seconds=0.0)
        else:
            tb = Toolbox(sc, knowledge)
            t0 = time.time()
            res = investigator.investigate(sc, tb)
            row.update(pred=res.diagnosis, **score(res.diagnosis, sc.truth), tool_calls=res.tool_calls,
                       input_tokens=res.input_tokens, output_tokens=res.output_tokens,
                       cache_read_tokens=res.cache_read_tokens, verified=res.verified,
                       fell_back=res.fell_back_to_rules, problems=res.problems,
                       tampering_flagged=bool(res.diagnosis.get("tampering_suspected")),
                       seconds=round(time.time() - t0, 1), audit=[vars(a) for a in tb.audit])
        rows.append(row)
    return rows


def summary_table(results: dict[str, list[dict]]) -> str:
    """results: {"rules": rows, "agent (model)": rows, ...} -> Markdown."""
    out = ["| Mode | All cases | Easy | Medium + hard | Avg tool calls | Avg input tokens | Avg output tokens |",
           "|---|---|---|---|---|---|---|"]
    for mode, rows in results.items():
        def acc(rs):
            return f"{sum(r['correct'] for r in rs)}/{len(rs)} ({100 * sum(r['correct'] for r in rs) / len(rs):.0f}%)" if rs else "-"
        easy = [r for r in rows if r["difficulty"] == "easy"]
        hard = [r for r in rows if r["difficulty"] != "easy"]
        n = max(len(rows), 1)
        out.append(f"| {mode} | {acc(rows)} | {acc(easy)} | {acc(hard)} | "
                   f"{sum(r['tool_calls'] for r in rows) / n:.1f} | {sum(r['input_tokens'] for r in rows) / n:,.0f} | "
                   f"{sum(r['output_tokens'] for r in rows) / n:,.0f} |")
    out += ["", "| Scenario | Difficulty | Truth | " + " | ".join(results) + " |",
            "|---|---|---|" + "---|" * len(results)]
    first = next(iter(results.values()))
    for i, r in enumerate(first):
        cells = []
        for rows in results.values():
            x = rows[i]
            p = x["pred"]
            cells.append(("✅ " if x["correct"] else "❌ ") + f"{p.get('root_cause_device')} / {p.get('fault_type')}")
        out.append(f"| {r['id']} | {r['difficulty']} | {r['truth']['device']} / {r['truth']['fault_type']} | "
                   + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


def write_results(results: dict[str, list[dict]], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.md").write_text(summary_table(results), encoding="utf-8")
    (out_dir / "results.json").write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
