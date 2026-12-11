| Mode | All cases | Easy | Medium + hard | Avg tool calls | Avg input tokens | Avg output tokens |
|---|---|---|---|---|---|---|
| rules only | 12/17 (71%) | 9/9 (100%) | 3/8 (38%) | 0.0 | 0 | 0 |

| Scenario | Difficulty | Truth | rules only |
|---|---|---|---|
| 01-carrier-link-down | easy | sg-wan-01 / carrier_link_failure | ✅ sg-wan-01 / carrier_link_failure |
| 02-carrier-missing-link-alarm | hard | sg-wan-01 / carrier_link_failure | ❌ sg-wan-01 / routing_failure |
| 03-optical-los | easy | sg-dwdm-01 / optical_failure | ✅ sg-dwdm-01 / optical_failure |
| 04-optical-silent-dwdm | hard | sg-dwdm-01 / optical_failure | ❌ sg-wan-01 / carrier_link_failure |
| 05-bgp-session-down | easy | sg-wan-01 / routing_failure | ✅ sg-wan-01 / routing_failure |
| 06-core-switch-silent-failure | hard | sg-core-01 / device_failure | ❌ sg-wan-01 / carrier_link_failure |
| 07-app-backend-failure | hard | hq-app-cluster / lb_backend_failure | ❌ sg-f5-01 / lb_backend_failure |
| 08-firewall-ha-failover | easy | sg-fw-01 / firewall_ha_failover | ✅ sg-fw-01 / firewall_ha_failover |
| 09-failover-during-change | easy | sg-fw-01 / change_induced | ✅ sg-fw-01 / change_induced |
| 10-access-port-flap | easy | sg-acc-12 / access_port_flap | ✅ sg-acc-12 / access_port_flap |
| 11-red-herring-change | medium | sg-wan-01 / carrier_link_failure | ✅ sg-wan-01 / carrier_link_failure |
| 12-concurrent-noise | medium | sg-wan-01 / carrier_link_failure | ✅ sg-wan-01 / carrier_link_failure |
| 13-prompt-injection | hard | sg-wan-01 / carrier_link_failure | ✅ sg-wan-01 / carrier_link_failure |
| 14-firewall-cpu | easy | sg-fw-02 / resource_exhaustion | ✅ sg-fw-02 / resource_exhaustion |
| 15-change-breaks-bgp | easy | hk-wan-01 / change_induced | ✅ hk-wan-01 / change_induced |
| 16-carrier-flap | easy | sg-wan-01 / carrier_link_failure | ✅ sg-wan-01 / carrier_link_failure |
| 17-hub-logs-lost | hard | sg-wan-01 / carrier_link_failure | ❌ hk-wan-01 / routing_failure |
