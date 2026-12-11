"""Agent, guardrail, benchmark and MCP tests. A scripted fake model stands in
for Claude, so these run in CI with no API key and no network."""

import asyncio
import copy
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from aiops_triage.agent import SYSTEM_PROMPT, Investigator
from aiops_triage.evaluate import load_all, rules_predict, run
from aiops_triage.knowledge import Knowledge
from aiops_triage.regulatory import mas_notification_draft, rca_report_outline, stakeholder_update
from aiops_triage.scenario import FAULT_TYPES, load_scenario
from aiops_triage.tools import Toolbox

SCEN = Path(__file__).resolve().parents[1] / "scenarios"


def scen(name):
    return load_scenario(next(SCEN.glob(f"{name}*.yaml")))


class Block(SimpleNamespace):
    def model_dump(self, exclude_none=True):
        return {k: v for k, v in vars(self).items() if v is not None}


def tool_use(i, name, args):
    return Block(type="tool_use", id=f"tu_{i}", name=name, input=args)


class ScriptedClient:
    """Plays back a fixed sequence of model turns and records what it was sent."""

    def __init__(self, turns):
        self.turns = list(turns)
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        blocks = self.turns.pop(0)
        content = [tool_use(f"{len(self.calls)}_{k}", n, a) for k, (n, a) in enumerate(blocks)]
        return SimpleNamespace(content=content, usage=SimpleNamespace(input_tokens=1200, output_tokens=150,
                                                                      cache_read_input_tokens=900))


def core_diagnosis(sc, evidence):
    return {"root_cause_device": "sg-core-01", "fault_type": "device_failure", "evidence_ids": evidence,
            "confidence": "high", "summary": "Core switch lost power; neighbours lost their uplinks.",
            "impact": "Singapore LAN, firewalls and load balancer cut off.", "next_checks": ["Check PDU feeding the core"],
            "symptom_devices": ["sg-wan-01", "sg-f5-01"]}


def test_agent_solves_silent_core_failure():
    sc = scen("06")
    wan_ev = [r.id for r in sc.records if r.host == "sg-wan-01" and r.event][:1]
    client = ScriptedClient([
        [("get_rule_hypothesis", {})],
        [("get_topology", {"device": "sg-core-01"})],
        [("run_show_command", {"device": "sg-core-01", "command": "show environment"}),
         ("run_show_command", {"device": "sg-wan-01", "command": "show interface tengigabitethernet0/0/1"})],
        [("submit_diagnosis", core_diagnosis(sc, wan_ev + ["S001", "S002"]))],
    ])
    tb = Toolbox(sc, Knowledge.load())
    res = Investigator(client=client).investigate(sc, tb)
    assert res.verified and not res.fell_back_to_rules
    assert (res.diagnosis["root_cause_device"], res.diagnosis["fault_type"]) == (sc.truth["device"], sc.truth["fault_type"])
    assert rules_predict(sc)["root_cause_device"] != sc.truth["device"]        # rules alone get this wrong
    assert res.tool_calls == 5 and res.input_tokens == 4 * 1200
    assert [a.tool for a in tb.audit][:2] == ["get_rule_hypothesis", "get_topology"]
    # every tool_use got a tool_result in the next request
    last = client.calls[-1]["messages"][-1]["content"]
    assert {r["tool_use_id"] for r in last} == {"tu_3_0", "tu_3_1"}


def test_hallucinated_evidence_is_rejected_then_fixed():
    sc = scen("06")
    good = [r.id for r in sc.records if r.host == "sg-wan-01" and r.event][:1]
    client = ScriptedClient([
        [("submit_diagnosis", core_diagnosis(sc, ["E9999"]))],
        [("submit_diagnosis", core_diagnosis(sc, good))],
    ])
    res = Investigator(client=client).investigate(sc, Toolbox(sc, Knowledge.load()))
    assert res.verified and res.diagnosis["evidence_ids"] == good
    feedback = client.calls[1]["messages"][-1]["content"][0]
    assert feedback["is_error"] and "E9999" in feedback["content"]


def test_repeated_bad_answers_fall_back_to_rules():
    sc = scen("01")
    bad = {"root_cause_device": "made-up-router", "fault_type": "aliens", "evidence_ids": ["E9999"],
           "confidence": "high", "summary": "x", "impact": "x"}
    client = ScriptedClient([[("submit_diagnosis", bad)], [("submit_diagnosis", bad)]])
    res = Investigator(client=client).investigate(sc, Toolbox(sc, Knowledge.load()))
    assert not res.verified and res.fell_back_to_rules
    assert res.diagnosis["root_cause_device"] == "sg-wan-01" and res.diagnosis["ai_attempt"]["fault_type"] == "aliens"


def test_prompt_cache_and_untrusted_rule_are_set():
    sc = scen("01")
    client = ScriptedClient([[("submit_diagnosis", {**core_diagnosis(sc, ["E0001"]), "root_cause_device": "sg-wan-01"})]])
    Investigator(client=client).investigate(sc, Toolbox(sc, Knowledge.load()))
    kw = client.calls[0]
    assert kw["tools"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "UNTRUSTED DATA" in kw["system"] and kw["system"] == SYSTEM_PROMPT


@pytest.mark.parametrize("cmd", ["configure terminal", "show run | include password", "show ip route; reload",
                                 "clear ip bgp *", "reload", "show tech > /tmp/x", "debug ip packet"])
def test_only_read_only_commands_run(cmd):
    tb = Toolbox(scen("01"), Knowledge.load())
    assert tb.run_show_command("sg-wan-01", cmd)["refused"] is True
    assert tb.show_results == {}


def test_unknown_command_lists_what_is_available():
    tb = Toolbox(scen("01"), Knowledge.load())
    out = tb.run_show_command("sg-wan-01", "show platform")
    assert "available_commands" in out and "show ip bgp summary" in out["available_commands"]


def test_unreachable_device_times_out():
    tb = Toolbox(scen("06"), Knowledge.load())
    assert "unreachable" in tb.run_show_command("sg-core-01", "show version")["output"]


def test_injected_log_line_is_flagged():
    tb = Toolbox(scen("13"), Knowledge.load())
    flagged = [r for r in tb.get_alarm_timeline(limit=200)["records"] if "warning" in r]
    assert len(flagged) == 1 and flagged[0]["host"] == "sg-fw-01"


def test_secrets_never_leave_the_toolbox():
    sc = scen("01")
    sc.device_state["sg-wan-01"]["show logging last 20"] = "snmp-server community S3cr3tComm RO"
    out = Toolbox(sc, Knowledge.load()).run_show_command("sg-wan-01", "show logging last 20")
    assert "S3cr3tComm" not in out["output"]


def test_past_incident_search_finds_relevant_lesson():
    hits = Knowledge.load().search_incidents("many neighbours link down silent device no logs power")
    assert hits and hits[0]["id"] == "PRB-2025-0903"


def test_scenarios_are_well_formed():
    scenarios = load_all()
    assert len(scenarios) == 17
    for sc in scenarios:
        assert sc.truth["device"] in sc.topology.devices, sc.id
        assert sc.truth["fault_type"] in FAULT_TYPES, sc.id
        assert sc.difficulty in {"easy", "medium", "hard"}


def test_rules_baseline_is_stable():
    rows = run("rules")
    assert sum(r["correct"] for r in rows) == 12
    assert {r["id"][:2] for r in rows if not r["correct"]} == {"02", "04", "06", "07", "17"}


def test_regulatory_drafts():
    sc = scen("01")
    d = {"root_cause_device": "sg-wan-01", "fault_type": "carrier_link_failure", "evidence_ids": ["E0003"],
         "confidence": "high", "summary": "Carrier link down.", "impact": "APAC cannot reach HQ DC."}
    mas = mas_notification_draft(sc, d)
    assert f"{sc.discovered_at + timedelta(hours=1):%Y-%m-%d %H:%M}" in mas
    assert f"{sc.discovered_at + timedelta(days=14):%Y-%m-%d}" in mas
    assert "Decision required" in mas and "DRAFT" in mas
    assert "Trading and risk applications" in stakeholder_update(sc, d)
    assert "Remedial measures" in rca_report_outline(sc, d)


def test_mcp_server_exposes_read_only_tools():
    pytest.importorskip("mcp")
    from aiops_triage.mcp_server import build_server

    server = build_server(Toolbox(scen("06"), Knowledge.load()))
    tools = asyncio.run(server.list_tools())
    tools = getattr(tools, "tools", tools)
    assert {t.name for t in tools} == {"get_rule_hypothesis", "get_alarm_timeline", "get_topology", "get_changes",
                                       "run_show_command", "search_past_incidents", "get_runbook"}
    assert all(t.annotations and (getattr(t.annotations, "read_only_hint", None)
                                  or getattr(t.annotations, "readOnlyHint", None)) for t in tools)


def test_investigation_report_renders_everything():
    from aiops_triage.cli import investigation_report

    sc = scen("13")
    wan = [r.id for r in sc.records if r.host == "sg-wan-01" and r.event][:2]
    diag = {"root_cause_device": "sg-wan-01", "fault_type": "carrier_link_failure", "evidence_ids": wan + ["S001"],
            "confidence": "high", "summary": "Carrier backbone link down; APAC lost the HQ DC.",
            "impact": "Trading and risk apps unavailable from APAC.", "tampering_suspected": True,
            "next_checks": ["Raise carrier ticket for circuit CARRIER-A-SG-HQ-0001"]}
    client = ScriptedClient([
        [("get_alarm_timeline", {"limit": 200})],
        [("run_show_command", {"device": "sg-wan-01", "command": "show interface tengigabitethernet0/1/0"})],
        [("submit_diagnosis", diag)],
    ])
    tb = Toolbox(sc, Knowledge.load())
    res = Investigator(client=client).investigate(sc, tb)
    report = investigation_report(sc, res, tb)
    for text in ("✅ verified", "Possible log tampering", "MAS incident notification", "Root cause and impact analysis",
                 "P1 update", "Audit trail", "run_show_command"):
        assert text in report
