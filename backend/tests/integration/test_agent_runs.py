from app.agent.orchestrator import AgentOrchestrator


def test_happy_run_succeeds(session):
    out = AgentOrchestrator().run(session, "what is opentelemetry", None)
    assert out.status == "success"
    assert out.trace_id
    assert out.summary


def test_tool_timeout_fails(session):
    out = AgentOrchestrator().run(session, "what is signoz", "tool_timeout")
    assert out.status == "failure"
    assert out.error_type == "TimeoutError"


def test_agent_loop_fails(session):
    out = AgentOrchestrator().run(session, "explain ai agents", "agent_loop")
    assert out.status == "failure"
    assert out.error_type == "LoopDetectedError"
    assert out.loop_iterations > 2
