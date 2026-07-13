import json
from pathlib import Path

from src.agent.service import resume_diagnosis, run_diagnosis
from src.observability.metrics import aggregate_run_metrics, aggregate_session_metrics, build_run_summary


def _event(event_id: str, event_type: str, name: str, status: str = "success", duration: float | None = 1.0,
           run_id: str = "run-1", **extra) -> dict:
    return {"event_id": event_id, "run_id": run_id, "session_id": "session-1", "turn_id": "turn-1",
            "event_type": event_type, "name": name, "status": status, "started_at": "2026-01-01T00:00:00+00:00",
            "finished_at": "2026-01-01T00:00:01+00:00", "duration_ms": duration,
            "input_summary": "", "output_summary": "", "error": None, "metadata": {}, **extra}


def test_empty_trace_returns_zero_metrics() -> None:
    metrics = aggregate_run_metrics([])
    assert metrics["event_count"] == 0 and metrics["total_duration_ms"] == 0
    assert metrics["slowest_event"] is None


def test_normal_aggregation_and_tool_statuses() -> None:
    events = [_event("w", "workflow", "diagnosis", duration=20), _event("n", "node", "normalize", duration=2),
              _event("t1", "tool", "read", "success", 3), _event("t2", "tool", "read", "empty", 4),
              _event("t3", "tool", "search", "failed", 8, error="failed"),
              _event("t4", "tool", "search", "skipped", 1), _event("l", "llm", "answer", "success", 5),
              _event("s", "storage", "save"), _event("v", "validation", "citation")]
    metrics = aggregate_run_metrics(events)
    assert metrics["event_count"] == 9 and metrics["node_count"] == 1
    assert [metrics[key] for key in ("tool_success_count", "tool_empty_count", "tool_failed_count", "tool_skipped_count")] == [1, 1, 1, 1]
    assert metrics["llm_call_count"] == metrics["llm_success_count"] == 1
    assert metrics["storage_call_count"] == metrics["validation_call_count"] == 1
    assert metrics["slowest_event"]["name"] == "diagnosis"
    assert metrics["slowest_tool"]["name"] == "search"
    assert "9 events" in build_run_summary(metrics)


def test_failed_llm_marks_fallback() -> None:
    metrics = aggregate_run_metrics([_event("l", "llm", "answer", "failed", error="unavailable")])
    assert metrics["llm_failed_count"] == 1 and metrics["fallback_used"] is True


def test_duplicates_missing_fields_and_invalid_status_are_explicit() -> None:
    event = _event("same", "node", "one")
    metrics = aggregate_run_metrics([event, event, {"run_id": "run-1", "event_id": "bad", "status": "wat"}])
    assert metrics["event_count"] == 2
    assert metrics["status_counts"]["invalid"] == 1
    assert metrics["warning_count"] >= 3


def test_multiple_runs_are_grouped() -> None:
    grouped = aggregate_run_metrics([_event("a", "node", "a", run_id="one"), _event("b", "node", "b", run_id="two")])
    assert set(grouped) == {"one", "two"}
    assert grouped["one"]["event_count"] == grouped["two"]["event_count"] == 1


def test_session_aggregation_and_sensitive_content_excluded() -> None:
    first = [_event("a", "tool", "read", run_id="one", input_summary="API_KEY=real-secret")]
    second = [_event("b", "llm", "answer", "failed", run_id="two", error="password=hunter2")]
    session = aggregate_session_metrics([first, second])
    assert session["run_count"] == 2 and session["totals"]["event_count"] == 2
    serialized = json.dumps(session)
    assert "real-secret" not in serialized and "hunter2" not in serialized


def test_service_generates_run_and_accumulated_session_metrics(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "ok")
    db = tmp_path / "sessions.db"
    first = run_diagnosis("first technical question", session_id="metrics", persist=True,
                          session_store_path=db, max_tool_calls=0)
    second = resume_diagnosis("metrics", "second technical question", session_store_path=db, max_tool_calls=0)
    assert first["run_metrics"]["run_id"] == first["run_id"]
    assert second["run_metrics"]["run_id"] == second["run_id"]
    assert second["session_metrics"]["run_count"] == 2
    assert set(second["session_metrics"]["runs"]) == {first["run_id"], second["run_id"]}
    assert second["session_metrics"]["totals"]["event_count"] >= first["run_metrics"]["event_count"]
