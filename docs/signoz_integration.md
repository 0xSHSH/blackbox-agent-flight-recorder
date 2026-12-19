# SigNoz Integration Matrix

| Capability | Data | Source | SigNoz view | Demo moment | Criterion |
|---|---|---|---|---|---|
| Traces | span tree per run | OTel SDK | Traces explorer | failed retrieval span | Best Use of SigNoz |
| Metrics | agent/tool/loop/token | OTel SDK | Dashboard | latency spike | Technical Excellence |
| Logs | structured events | OTel logs | Logs explorer | LOOP_DETECTED | Best Use of SigNoz |
| Trace↔metric | run_id correlation | attributes | Query Builder | evidence panel | Technical Excellence |
| Alerts | threshold breach | SigNoz Alerts | Alerts | alert fires | Potential Impact |
| MCP | evidence queries | MCP server | investigation | root cause | Creativity |
| Dashboards | reliability pack | SigNoz | Dashboard | before/after | Presentation |

SigNoz is the operational brain: the investigation engine cannot diagnose
without querying it through the MCP server.
