from pathlib import Path

from src.agent.service import build_initial_state, resume_diagnosis, run_diagnosis
from src.graph.v2_nodes import generate_answer_v2
from src.observability.trace import fail_event, finish_event, start_event, summarize, summarize_trace
from src.tools.executor import execute_tool


CTX = {"run_id": "run-1", "session_id": "session-1", "turn_id": "turn-1"}


def test_event_start_finish_and_failure_are_serializable() -> None:
    running = start_event(**CTX, event_type="node", name="test", input_summary="input")
    completed = finish_event(running, "output")
    failed = fail_event(running, ValueError("bad"))
    assert running["status"] == "running" and running["finished_at"] is None
    assert completed["status"] == "success" and completed["duration_ms"] >= 0
    assert failed["status"] == "failed" and "bad" in failed["error"]
    assert {completed[key] for key in ("run_id", "session_id", "turn_id")} == set(CTX.values())


def test_summary_redacts_and_truncates_sensitive_values() -> None:
    value = summarize({"api_key": "real-secret", "text": "TOKEN=abc\n" + "x" * 800})
    assert "real-secret" not in value and "abc" not in value
    assert "[REDACTED]" in value and len(value) <= 500


def test_tool_and_node_events_are_recorded(monkeypatch) -> None:
    events = []
    execute_tool("read_text_file", {"file_path": "requirements.txt"}, trace_events=events, trace_context=CTX)
    assert events[-1]["event_type"] == "tool"
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "ok")
    result = run_diagnosis("ModuleNotFoundError: No module named 'dotenv'", max_tool_calls=0)
    assert any(event["event_type"] == "node" for event in result["trace_events"])
    assert any(event["event_type"] == "workflow" for event in result["trace_events"])


def test_llm_failure_event_is_recorded(monkeypatch) -> None:
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "LLM_ERROR: secret failure")
    state = build_initial_state("dependency issue")
    result = generate_answer_v2(state)
    event = next(item for item in result["trace_events"] if item["event_type"] == "llm")
    assert event["status"] == "failed"


def test_trace_failure_does_not_affect_diagnosis(monkeypatch) -> None:
    monkeypatch.setattr("src.graph.workflow.finish_event", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("trace down")))
    result = run_diagnosis("unclear")
    assert result["final_answer"]


def test_multiturn_trace_is_scoped_to_current_session_and_turn(monkeypatch) -> None:
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "ok")
    first = run_diagnosis("first technical question", session_id="one", max_tool_calls=0)
    second = run_diagnosis("second technical question", previous_state=first, max_tool_calls=0)
    other = run_diagnosis("other technical question", session_id="two", max_tool_calls=0)
    assert all(item["session_id"] == "one" and item["turn_id"] == second["turn_id"] for item in second["trace_events"])
    assert all(item["session_id"] == "two" for item in other["trace_events"])


def test_sqlite_restore_starts_fresh_trace(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "ok")
    db = tmp_path / "sessions.db"
    first = run_diagnosis("first technical question", session_id="saved", persist=True, session_store_path=db, max_tool_calls=0)
    second = resume_diagnosis("saved", "second technical question", session_store_path=db, max_tool_calls=0)
    assert first["run_id"] != second["run_id"]
    assert any(item["name"] == "sqlite_restore" for item in second["trace_events"])
    assert all(item["run_id"] == second["run_id"] for item in second["trace_events"])
    assert summarize_trace(second["trace_events"])["total_events"] == len(second["trace_events"])
