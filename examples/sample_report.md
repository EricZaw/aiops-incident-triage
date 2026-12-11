# Incident Triage Report

- Raw events parsed: **54** (6 unrecognised lines skipped)
- After de-duplication: **22**
- Incidents: **3**
- Noise reduction: **94%** (events to incidents)

| Incident | Severity | Window | Devices | Probable root cause | Change? | Status |
|---|---|---|---|---|---|---|
| INC-001 | P1 | 02:14–02:59 | 4 | sg-wan-01: link TenGigabitEthernet0/1/0 | - | Recovered |
| INC-003 | P2 | 22:31–22:31 | 2 | sg-fw-01: ha_failover Active to state Passive | CHG0012345 | Check HA |
| INC-002 | P3 | 15:02–15:02 | 1 | sg-acc-12: link GigabitEthernet1/0/24 | - | Recovered |

## INC-001 (P1)

### Summary
P1 incident across 4 device(s) at Hong Kong, Singapore, Tokyo: 38 raw events reduced to 18.
### Probable root cause
`link` on **sg-wan-01** (wan-router, Singapore), object `TenGigabitEthernet0/1/0`, first seen 02:14:03. The other events are on dependent or peer devices and are treated as symptoms.
### Impact
Services affected: APAC to HQ DC connectivity (carrier backbone), Hong Kong office access to HQ DC, Tokyo office access to HQ DC, Trading and risk applications (hosted in HQ DC).
### Status
Root-cause object has recovered.

<details><summary>Timeline</summary>

```
2026-11-18T02:14:03+08:00 sg-wan-01 %LINK-3-UPDOWN: Interface TenGigabitEthernet0/1/0, changed state to down
2026-11-18T02:14:04+08:00 sg-wan-01 %BGP-5-ADJCHANGE: neighbor 192.0.2.1 Down BFD adjacency down
2026-11-18T02:14:05+08:00 sg-wan-01 %BGP-5-ADJCHANGE: neighbor 10.255.0.1 Down Interface flap
2026-11-18T02:14:06+08:00 hk-wan-01 %BGP-5-ADJCHANGE: neighbor 10.255.0.1 Down Hold timer expired
2026-11-18T02:14:07+08:00 tyo-wan-01 %BGP-5-ADJCHANGE: neighbor 10.255.0.1 Down Hold timer expired
2026-11-18T02:14:20+08:00 sg-f5-01 Pool /Common/pool_hq_trading member /Common/10.50.10.11:443 monitor status down. [ /Common/https_head: down ]   [+5 repeats]
2026-11-18T02:14:21+08:00 sg-f5-01 Pool /Common/pool_hq_trading member /Common/10.50.10.12:443 monitor status down. [ /Common/https_head: down ]   [+5 repeats]
2026-11-18T02:14:22+08:00 sg-f5-01 Pool /Common/pool_hq_risk member /Common/10.50.20.11:8443 monitor status down. [ /Common/https_head: down ]   [+5 repeats]
2026-11-18T02:14:23+08:00 sg-f5-01 Pool /Common/pool_hq_risk member /Common/10.50.20.12:8443 monitor status down. [ /Common/https_head: down ]   [+5 repeats]
2026-11-18T02:58:40+08:00 sg-wan-01 %LINK-3-UPDOWN: Interface TenGigabitEthernet0/1/0, changed state to up
2026-11-18T02:58:45+08:00 sg-wan-01 %BGP-5-ADJCHANGE: neighbor 192.0.2.1 Up
2026-11-18T02:58:47+08:00 sg-wan-01 %BGP-5-ADJCHANGE: neighbor 10.255.0.1 Up
2026-11-18T02:58:50+08:00 hk-wan-01 %BGP-5-ADJCHANGE: neighbor 10.255.0.1 Up
2026-11-18T02:58:51+08:00 tyo-wan-01 %BGP-5-ADJCHANGE: neighbor 10.255.0.1 Up
2026-11-18T02:59:10+08:00 sg-f5-01 Pool /Common/pool_hq_trading member /Common/10.50.10.11:443 monitor status up. [ /Common/https_head: up ]
2026-11-18T02:59:10+08:00 sg-f5-01 Pool /Common/pool_hq_trading member /Common/10.50.10.12:443 monitor status up. [ /Common/https_head: up ]
2026-11-18T02:59:10+08:00 sg-f5-01 Pool /Common/pool_hq_risk member /Common/10.50.20.11:8443 monitor status up. [ /Common/https_head: up ]
2026-11-18T02:59:10+08:00 sg-f5-01 Pool /Common/pool_hq_risk member /Common/10.50.20.12:8443 monitor status up. [ /Common/https_head: up ]
```
</details>

## INC-003 (P2)

### Summary
P2 incident across 2 device(s) at Singapore: 2 raw events reduced to 2.
### Probable root cause
`ha_failover` on **sg-fw-01** (firewall, Singapore), object `Active to state Passive`, first seen 22:31:12. The other events are on dependent or peer devices and are treated as symptoms.
**Possibly change-related:** CHG0012345 (PAN-OS upgrade on Singapore firewall HA pair)
### Impact
Services affected: Internet and partner access.
### Status
State change, not an outage by itself: confirm the HA pair is healthy and in sync.

<details><summary>Timeline</summary>

```
2026-11-18T22:31:12+08:00 sg-fw-01 HA Group 1: Moved from state Active to state Passive
2026-11-18T22:31:40+08:00 sg-fw-02 dataplane cpu utilization high (92%)
```
</details>

## INC-002 (P3)

### Summary
P3 incident across 1 device(s) at Singapore: 14 raw events reduced to 2.
### Probable root cause
`link` on **sg-acc-12** (access-switch, Singapore), object `GigabitEthernet1/0/24`, first seen 15:02:00.
**Flapping:** the root-cause object changed state 7+ times; check the physical layer (cable, optic, port errors) before anything else.
### Impact
Services affected: Level 12 user access.
### Status
Root-cause object has recovered.

<details><summary>Timeline</summary>

```
2026-11-18T15:02:00+08:00 sg-acc-12 %LINK-3-UPDOWN: Interface GigabitEthernet1/0/24, changed state to down   [+6 repeats]
2026-11-18T15:02:25+08:00 sg-acc-12 %LINK-3-UPDOWN: Interface GigabitEthernet1/0/24, changed state to up   [+6 repeats]
```
</details>
