> **Illustrative example.** Produced by the scripted test model in `tests/test_agent.py` to show the report format, guardrails and drafts. It is not a live Claude run; run `aiops-triage investigate` with an API key for a real one. Token counts below are the stub's placeholders.

# Investigation: Core switch power failure: neighbours report link down, core is silent

**Diagnosis:** device_failure at **sg-core-01** (confidence high): ✅ verified

Every device connected to sg-core-01 lost its uplink at 02:14:02 and the core is unreachable, with the console server reporting no power. The rule engine's carrier-link hypothesis is a symptom.

**Impact:** Singapore LAN, firewalls and load balancer isolated; APAC users cannot reach trading and risk applications.

**Evidence:** E0003, E0008, S001, S002

**Next checks (read-only):**
- Dispatch DC hands-and-eyes to check PDU and both PSUs on sg-core-01
- Confirm carrier link Te0/1/0 is still up on sg-wan-01
- Escalate to network on-call manager (P1)

_Model calls: 4, tool calls: 6, tokens in/out: 4,800/600 (cache reads 3,600)_

---

**P1 update: 02:14 SGT**  _(next update by 02:44)_

- **What is happening:** Every device connected to sg-core-01 lost its uplink at 02:14:02 and the core is unreachable, with the console server reporting no power. The rule engine's carrier-link hypothesis is a symptom.
- **Impact:** Singapore LAN, firewalls and load balancer isolated; APAC users cannot reach trading and risk applications.
- **Services affected:** APAC to HQ DC connectivity (carrier backbone), Internet and partner access, Level 12 user access, Trading and risk applications (hosted in HQ DC)
- **Probable cause:** device failure on sg-core-01 (confidence: high)
- **Actions in progress:** Dispatch DC hands-and-eyes to check PDU and both PSUs on sg-core-01; Confirm carrier link Te0/1/0 is still up on sg-wan-01; Escalate to network on-call manager (P1)

_DRAFT generated with AI assistance for human review. Not sent anywhere. Facts must be confirmed by the incident manager before use._

---

### MAS incident notification: draft

| Field | Draft |
|---|---|
| Discovered | 2026-11-20 02:14 SGT |
| Notification due | **as soon as possible, not later than 2026-11-20 03:14 SGT** (if assessed as a relevant incident) |
| Relevant incident? | **Decision required:** severe and widespread impact on operations, or material impact on service to customers? |
| Description | Every device connected to sg-core-01 lost its uplink at 02:14:02 and the core is unreachable, with the console server reporting no power. The rule engine's carrier-link hypothesis is a symptom. |
| Systems / services affected | APAC to HQ DC connectivity (carrier backbone), Internet and partner access, Level 12 user access, Trading and risk applications (hosted in HQ DC) |
| Impact on operations and customers | Singapore LAN, firewalls and load balancer isolated; APAC users cannot reach trading and risk applications. |
| Suspected cause | device failure at sg-core-01 |
| Current status | to confirm (restoration actions and ETA) |
| Root cause and impact analysis report due | 2026-12-04 (or a longer period MAS allows) |

_DRAFT generated with AI assistance for human review. Not sent anywhere. Facts must be confirmed by the incident manager before use. Use the firm's official MAS incident reporting template and channel._

---

### Root cause and impact analysis report: outline

1. **Executive summary**: Every device connected to sg-core-01 lost its uplink at 02:14:02 and the core is unreachable, with the console server reporting no power. The rule engine's carrier-link hypothesis is a symptom.
2. **Root cause analysis**: device failure at sg-core-01. Supporting evidence: E0003, E0008, S001, S002. _(Confirm with vendor/carrier reports.)_
3. **Impact** on (i) compliance with applicable laws and regulations, (ii) operations, (iii) service to customers: Singapore LAN, firewalls and load balancer isolated; APAC users cannot reach trading and risk applications.
4. **Remedial measures** taken to address the root cause and consequences: _to complete_

_DRAFT generated with AI assistance for human review. Not sent anywhere. Facts must be confirmed by the incident manager before use._

---

### Audit trail (every tool call)

| Time | Tool | Arguments | Result (truncated) |
|---|---|---|---|
| 2026-12-10T14:15:48+00:00 | get_rule_hypothesis | `{}` | {"note": "Rule-based correlation assumes the primary alarm was logged. Missing alarms, silent devices and non-network causes can make it wrong: verify before tr... |
| 2026-12-10T14:15:48+00:00 | get_topology | `{"device": "sg-core-01"}` | {"name": "sg-core-01", "role": "core-switch", "site": "Singapore", "upstream": ["sg-wan-01"], "all_dependencies": ["sg-dwdm-01", "sg-wan-01"], "downstream_depen... |
| 2026-12-10T14:15:48+00:00 | search_past_incidents | `{"query": "many neighbours link down silent device power"}` | {"matches": [{"id": "PRB-2025-0903", "title": "Core switch power supply failure", "symptoms": "Many devices reported link down on their uplinks at the same seco... |
| 2026-12-10T14:15:48+00:00 | run_show_command | `{"device": "sg-core-01", "command": "show environment"}` | {"id": "S001", "device": "sg-core-01", "command": "show environment", "output": "% Connection timed out: device unreachable (no response on management or consol... |
| 2026-12-10T14:15:48+00:00 | run_show_command | `{"device": "sg-wan-01", "command": "show interface tengigabitethernet0/0/1"}` | {"id": "S002", "device": "sg-wan-01", "command": "show interface tengigabitethernet0/0/1", "output": "TenGigabitEthernet0/0/1 is down, line protocol is down\n  ... |
