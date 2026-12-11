"""Tests run on the bundled sample data, so they need no network or API key."""

from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from aiops_triage.cli import main
from aiops_triage.correlate import correlate
from aiops_triage.parser import parse_line, parse_lines
from aiops_triage.summarize import evidence, llm_summary, redact
from aiops_triage.topology import Topology, load_changes

DATA = Path(__file__).resolve().parents[1] / "data"


def load():
    topo = Topology.load(str(DATA / "topology.yaml"))
    changes = load_changes(str(DATA / "changes.yaml"))
    with open(DATA / "sample_syslog.log", encoding="utf-8") as fh:
        events, skipped = parse_lines(fh)
    return topo, changes, events, skipped


def by_root(incidents, host):
    return next(i for i in incidents if i.root_cause and i.root_cause.host == host)


def test_parser_handles_multiple_vendors():
    assert parse_line("2026-11-18T02:14:04+08:00 r1 %BGP-5-ADJCHANGE: neighbor 192.0.2.1 Down BFD").event_type == "bgp"
    assert parse_line("2026-11-18T02:14:20+08:00 lb1 Pool /Common/p member /Common/1.1.1.1:443 monitor status down").event_type == "lb_member"
    assert parse_line("2026-11-18T22:31:12+08:00 fw1 HA Group 1: Moved from state Active to state Passive").state == "change"
    assert parse_line("not a syslog line") is None


def test_carrier_outage_is_one_incident_with_link_as_root_cause():
    topo, changes, events, _ = load()
    incidents = correlate(events, topo, changes)
    inc = by_root(incidents, "sg-wan-01")
    assert inc.root_cause.event_type == "link"          # physical layer beats BGP symptoms
    assert {"hk-wan-01", "tyo-wan-01", "sg-f5-01"} <= set(inc.devices)
    assert inc.severity == "P1"
    assert inc.resolved                                  # recovery 44 minutes later is linked back


def test_noise_is_reduced():
    topo, changes, events, _ = load()
    incidents = correlate(events, topo, changes)
    assert len(incidents) == 3
    assert sum(len(i.events) for i in incidents) < len(events) / 2


def test_access_flapping_is_low_priority_and_flagged():
    topo, changes, events, _ = load()
    inc = by_root(correlate(events, topo, changes), "sg-acc-12")
    assert inc.severity == "P3"
    assert inc.repeats.get(id(inc.root_cause), 0) >= 3


def test_failover_during_change_window_is_flagged():
    topo, changes, events, _ = load()
    inc = by_root(correlate(events, topo, changes), "sg-fw-01")
    assert [c.id for c in inc.related_changes] == ["CHG0012345"]
    assert "sg-fw-02" in inc.devices                     # HA peer joins the same incident


def test_unrelated_devices_are_not_merged():
    topo, changes, events, _ = load()
    incidents = correlate(events, topo, changes, window=timedelta(hours=24))
    assert len({i.id for i in incidents if "sg-fw-01" in i.devices}) == 1


def test_redaction_and_ip_masking():
    text = redact("login password=Sup3rS3cret! community public from 10.0.9.50", mask_ips=True)
    assert "Sup3rS3cret" not in text and "10.0.9.50" not in text and "[REDACTED]" in text


def test_llm_is_skipped_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    topo, changes, events, _ = load()
    assert llm_summary(correlate(events, topo, changes)[0], topo) is None


def test_llm_gets_only_redacted_evidence():
    topo, changes, events, _ = load()
    inc = correlate(events, topo, changes)[0]
    seen = {}

    class FakeMessages:
        def create(self, **kwargs):
            seen.update(kwargs)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text="### Summary\nok")])

    out = llm_summary(inc, topo, mask_ips=True, client=SimpleNamespace(messages=FakeMessages()))
    assert out.startswith("### Summary")
    prompt = seen["messages"][0]["content"]
    assert "x.x.x.x" in prompt and "10.255.0.1" not in prompt
    assert "read-only" in seen["system"] and seen["temperature"] == 0
    assert prompt == evidence(inc, topo, mask_ips=True)


def test_llm_failure_falls_back_gracefully():
    topo, changes, events, _ = load()
    inc = correlate(events, topo, changes)[0]

    class Broken:
        def create(self, **kwargs):
            raise TimeoutError

    out = llm_summary(inc, topo, client=SimpleNamespace(messages=Broken()))
    assert "unavailable" in out


def test_cli_writes_report_and_json(tmp_path):
    out, js = tmp_path / "r.md", tmp_path / "i.json"
    rc = main(["--logs", str(DATA / "sample_syslog.log"), "--topology", str(DATA / "topology.yaml"),
               "--changes", str(DATA / "changes.yaml"), "--out", str(out), "--json", str(js)])
    assert rc == 0 and "Incident Triage Report" in out.read_text() and js.read_text().startswith("[")
