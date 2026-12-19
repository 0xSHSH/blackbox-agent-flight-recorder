from app.investigation.detectors import detect
from app.investigation.mcp_client import RawEvidence


def test_tool_timeout_detected():
    ev = [RawEvidence("trace", "local_snapshot", "timeout", 5000.0, 2000.0,
                      {"span_name": "blackbox.retrieval.search"})]
    d = detect("tool_timeout", ev)
    assert d.fault_type == "tool_timeout"
    assert "exceeded" in d.deterministic_conclusion


def test_agent_loop_detected():
    ev = [RawEvidence("metric", "local_snapshot", "loop", 4.0, 2.0,
                      {"metric": "blackbox.agent.loop_iterations"})]
    d = detect("agent_loop", ev)
    assert d.fault_type == "agent_loop"


def test_no_false_positive_below_threshold():
    ev = [RawEvidence("trace", "local_snapshot", "ok", 100.0, 2000.0, {})]
    d = detect("tool_timeout", ev)
    # falls through to default conclusion (no breach)
    assert "failed" in d.deterministic_conclusion.lower()
