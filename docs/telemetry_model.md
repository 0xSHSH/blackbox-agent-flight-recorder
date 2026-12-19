# Telemetry Model

## Service
`blackbox-agent-orchestrator` (resource attrs: service.name, service.version, deployment.environment)

## Trace tree — successful run
```
blackbox.agent.run
├── blackbox.agent.plan            (iteration 0 -> search)
├── blackbox.retrieval.search      (OK, doc_count=3)
├── blackbox.agent.plan            (iteration 1 -> synthesize)
├── blackbox.tool.execute          (citation_formatter)
└── blackbox.response.validate
    └── blackbox.llm.generate      (gen_ai.* attrs)
```

## Trace tree — tool timeout
```
blackbox.agent.run                 (ERROR)
├── blackbox.agent.plan
└── blackbox.retrieval.search      (ERROR, event: fault.injected, exception: TimeoutError)
```

## Trace tree — agent loop
```
blackbox.agent.run                 (ERROR, event: loop.detected)
├── blackbox.agent.plan  x N
└── blackbox.retrieval.search x N
```

## GenAI attributes (official) — on blackbox.llm.generate
- gen_ai.system, gen_ai.operation.name, gen_ai.request.model
- gen_ai.usage.input_tokens, gen_ai.usage.output_tokens, gen_ai.conversation.id

## BlackBox custom attributes (namespaced)
- blackbox.run_id, blackbox.incident_id, blackbox.replay_id, blackbox.fault_mode,
  blackbox.loop_iteration, blackbox.tool.name, blackbox.search_query, blackbox.doc_count

## Redaction
Prompts and retrieved documents are never exported; only a redacted marker
(`<redacted len=.. sha=..>`) and token counts are attached.
