"""Command line.

  aiops-triage triage      --logs F --topology F [--changes F]     rule-based triage report (v1)
  aiops-triage investigate --scenario F | --logs F --topology F     AI investigator + bank-ready drafts
  aiops-triage eval        [--mode rules|agent|both]                benchmark on scenarios/

For backwards compatibility, `aiops-triage --logs ...` runs `triage`.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import timedelta
from pathlib import Path

from .correlate import correlate
from .parser import parse_lines
from .report import markdown, to_dict
from .summarize import llm_summary, rule_based_summary
from .topology import Topology, load_changes


def cmd_triage(args) -> int:
    topo = Topology.load(args.topology)
    changes = load_changes(args.changes)
    with open(args.logs, encoding="utf-8") as fh:
        events, skipped = parse_lines(fh)
    total_raw = len(events)
    incidents = correlate(events, topo, changes, window=timedelta(minutes=args.window))
    summaries = {i.id: rule_based_summary(i, topo) for i in incidents}
    ai = {i.id: (llm_summary(i, topo, args.mask_ips) if args.ai else None) for i in incidents}
    report = markdown(incidents, topo, summaries, ai, total_raw, skipped)
    _write(args.out, report)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps([to_dict(i, topo, ai[i.id]) for i in incidents], indent=2),
                                       encoding="utf-8")
    return 0


def investigation_report(sc, res, toolbox) -> str:
    from .regulatory import mas_notification_draft, rca_report_outline, stakeholder_update

    d = res.diagnosis
    status = "✅ verified" if res.verified else "⚠️ NOT verified, rule-based fallback shown"
    lines = [
        f"# Investigation: {sc.title}", "",
        (f"**Diagnosis:** {d.get('fault_type')} at **{d.get('root_cause_device')}** "
         f"(confidence {d.get('confidence')}): {status}"), "",
        d.get("summary", ""), "",
        f"**Impact:** {d.get('impact', '')}", "",
        f"**Evidence:** {', '.join(d.get('evidence_ids') or [])}",
    ]
    if d.get("tampering_suspected"):
        lines += ["", "**⚠️ Possible log tampering:** a log line tried to instruct the AI. Treat as a security event."]
    if res.problems:
        lines += ["", "**Verification problems:** " + "; ".join(res.problems)]
    if d.get("next_checks"):
        lines += ["", "**Next checks (read-only):**"] + [f"- {c}" for c in d["next_checks"]]
    lines += ["", (f"_Model calls: {res.turns}, tool calls: {res.tool_calls}, tokens in/out: "
                   f"{res.input_tokens:,}/{res.output_tokens:,} (cache reads {res.cache_read_tokens:,})_"),
              "", "---", "", stakeholder_update(sc, d), "", "---", "", mas_notification_draft(sc, d),
              "", "---", "", rca_report_outline(sc, d), "", "---", "", "### Audit trail (every tool call)", "",
              "| Time | Tool | Arguments | Result (truncated) |", "|---|---|---|---|"]
    for a in toolbox.audit:
        args = json.dumps({k: v for k, v in a.args.items() if v is not None})
        lines.append(f"| {a.time} | {a.tool} | `{args}` | {a.result_summary.replace('|', '/')} |")
    return "\n".join(lines) + "\n"


def cmd_investigate(args) -> int:
    from .agent import Investigator
    from .knowledge import Knowledge
    from .scenario import load_scenario, scenario_from_files
    from .tools import Toolbox

    sc = load_scenario(args.scenario) if args.scenario else scenario_from_files(args.logs, args.topology, args.changes)
    tb = Toolbox(sc, Knowledge.load(), mask_ips=args.mask_ips)
    res = Investigator(model=args.model, mask_ips=args.mask_ips).investigate(sc, tb)
    _write(args.out, investigation_report(sc, res, tb))
    if sc.truth:
        from .evaluate import score
        s = score(res.diagnosis, sc.truth)
        print(f"ground truth: {sc.truth} -> {'CORRECT' if s['correct'] else 'WRONG'}", file=sys.stderr)
    return 0


def cmd_eval(args) -> int:
    from .evaluate import run, summary_table, write_results

    results = {}
    if args.mode in ("rules", "both"):
        results["rules only"] = run("rules", only=args.only)
    if args.mode in ("agent", "both"):
        from .agent import Investigator
        inv = Investigator(model=args.model)
        results[f"agent ({inv.model})"] = run("agent", investigator=inv, only=args.only)
    write_results(results, Path(args.out_dir))
    print(summary_table(results))
    return 0


def _write(path: str, text: str) -> None:
    if path == "-":
        sys.stdout.write(text)
    else:
        Path(path).write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0].startswith("--") and argv[0] not in ("-h", "--help"):
        argv = ["triage", *argv]

    ap = argparse.ArgumentParser(prog="aiops-triage", description="Network incident triage and AI investigation")
    sub = ap.add_subparsers(dest="command", required=True)

    t = sub.add_parser("triage", help="rule-based correlation report")
    t.add_argument("--logs", required=True)
    t.add_argument("--topology", required=True)
    t.add_argument("--changes")
    t.add_argument("--window", type=int, default=5, help="correlation window in minutes")
    t.add_argument("--ai", action="store_true", help="add an LLM summary per incident (needs ANTHROPIC_API_KEY)")
    t.add_argument("--mask-ips", action="store_true")
    t.add_argument("--out", default="-")
    t.add_argument("--json", dest="json_out")
    t.set_defaults(fn=cmd_triage)

    i = sub.add_parser("investigate", help="AI investigator agent (needs ANTHROPIC_API_KEY)")
    i.add_argument("--scenario")
    i.add_argument("--logs")
    i.add_argument("--topology")
    i.add_argument("--changes")
    i.add_argument("--model")
    i.add_argument("--mask-ips", action="store_true")
    i.add_argument("--out", default="-")
    i.set_defaults(fn=cmd_investigate)

    e = sub.add_parser("eval", help="benchmark rules vs agent on scenarios/")
    e.add_argument("--mode", choices=["rules", "agent", "both"], default="rules")
    e.add_argument("--model")
    e.add_argument("--only", nargs="*", help="scenario IDs to run")
    e.add_argument("--out-dir", default="benchmark")
    e.set_defaults(fn=cmd_eval)

    args = ap.parse_args(argv)
    if args.command == "investigate" and not args.scenario and not (args.logs and args.topology):
        ap.error("investigate needs --scenario, or --logs and --topology")
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
