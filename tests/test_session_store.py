import sqlite3
from copy import deepcopy
from pathlib import Path

from src.agent.service import build_initial_state, resume_diagnosis, run_diagnosis
from src.models.session import append_assistant_turn, merge_user_turn
from src.storage.session_store import (
    delete_session, init_session_store, list_sessions, load_session_state,
    save_session_state, session_exists,
)


def _state(session_id: str = "session-a", question: str = "first") -> dict:
    state = build_initial_state(question, session_id=session_id)
    state["evidence"] = [{
        "evidence_id": "id-1", "citation_id": "E1", "source_type": "project",
        "source": "README.md", "locator": "line:1", "content": "项目说明",
        "relevance": None, "status": "accepted", "supports": ["docs"], "metadata": {},
    }]
    return append_assistant_turn(state, "answer [E1]")


def test_save_and_load_first_turn_state(tmp_path: Path) -> None:
    db = tmp_path / "nested" / "sessions.db"
    state = _state()
    save_session_state(state, db)
    loaded = load_session_state("session-a", db)
    assert db.exists()
    assert loaded["session_id"] == state["session_id"]
    assert loaded["run_id"] == state["run_id"]
    assert loaded["messages"] == state["messages"]
    assert loaded["evidence"][0]["citation_id"] == "E1"
    assert loaded["evidence"][0]["content"] == "项目说明"


def test_same_session_second_turn_upserts_and_preserves_run_chain(tmp_path: Path) -> None:
    db = tmp_path / "sessions.db"
    first = _state()
    save_session_state(first, db)
    created_at = list_sessions(db_path=db)[0]["created_at"]
    second = merge_user_turn(first, "second", run_id="run-two")
    second = append_assistant_turn(second, "second answer")
    save_session_state(second, db)
    rows = list_sessions(db_path=db)
    loaded = load_session_state("session-a", db)
    assert len(rows) == 1
    assert rows[0]["created_at"] == created_at
    assert loaded["turn_index"] == 2
    assert loaded["run_id"] == "run-two"
    assert loaded["previous_run_id"] == first["run_id"]


def test_different_sessions_are_isolated_and_listed_latest_first(tmp_path: Path) -> None:
    db = tmp_path / "sessions.db"
    first = _state("one")
    second = _state("two")
    save_session_state(first, db)
    save_session_state(second, db)
    rows = list_sessions(db_path=db)
    assert [row["session_id"] for row in rows] == ["two", "one"]
    assert load_session_state("one", db)["session_id"] == "one"
    assert load_session_state("two", db)["session_id"] == "two"


def test_delete_and_exists(tmp_path: Path) -> None:
    db = tmp_path / "sessions.db"
    save_session_state(_state(), db)
    assert session_exists("session-a", db) is True
    assert delete_session("session-a", db) is True
    assert delete_session("session-a", db) is False
    assert session_exists("session-a", db) is False


def test_old_state_missing_session_fields_is_completed(tmp_path: Path) -> None:
    db = tmp_path / "sessions.db"
    old = {"session_id": "legacy", "run_id": "old-run", "turn_index": 1,
           "schema_version": "2.0", "user_question": "old", "evidence": []}
    save_session_state(old, db)
    loaded = load_session_state("legacy", db)
    assert loaded["session_id"] == "legacy"
    assert loaded["messages"] == []
    assert loaded["confirmed_facts"] == []
    assert loaded["awaiting_user_input"] is False


def test_future_schema_is_rejected_on_load(tmp_path: Path) -> None:
    db = tmp_path / "sessions.db"
    init_session_store(db)
    with sqlite3.connect(db) as connection:
        connection.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("future", "run", 1, "9.0", '{"session_id":"future","schema_version":"9.0"}',
             "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"),
        )
    try:
        load_session_state("future", db)
    except ValueError as exc:
        assert "Unsupported future schema_version" in str(exc)
    else:
        raise AssertionError("future schema must be rejected")


class _Workflow:
    def invoke(self, state: dict) -> dict:
        return {**state, "final_answer": "done", "needs_clarification": False,
                "clarification_question": "", "missing_information": []}


def test_storage_failure_does_not_destroy_completed_result(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("src.agent.service.get_compiled_workflow", lambda version="v2": _Workflow())
    directory_instead_of_db = tmp_path / "not-a-db"
    directory_instead_of_db.mkdir()
    result = run_diagnosis("question", persist=True, session_store_path=directory_instead_of_db)
    assert result["final_answer"] == "done"
    assert result["errors"][-1]["error_type"] == "session_store_error"
    assert result["errors"][-1]["recoverable"] is True


def test_resume_diagnosis_loads_and_continues_next_turn(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "sessions.db"
    workflow = _Workflow()
    monkeypatch.setattr("src.agent.service.get_compiled_workflow", lambda version="v2": workflow)
    first = run_diagnosis("first", session_id="resume-me", persist=True, session_store_path=db)
    second = resume_diagnosis("resume-me", "second", session_store_path=db)
    loaded = load_session_state("resume-me", db)
    assert second["session_id"] == first["session_id"]
    assert second["turn_index"] == 2
    assert second["previous_run_id"] == first["run_id"]
    assert loaded["run_id"] == second["run_id"]
    assert [message["role"] for message in loaded["messages"]] == ["user", "assistant", "user", "assistant"]


def test_sensitive_values_and_runtime_objects_are_not_persisted(tmp_path: Path) -> None:
    db = tmp_path / "sessions.db"
    state = _state()
    state["api_key"] = "real-secret"
    state["runtime"] = lambda: None
    state["evidence"].append({
        "evidence_id": "env", "citation_id": "E2", "source_type": "project", "source": ".env",
        "locator": None, "content": "DEEPSEEK_API_KEY=real-secret", "relevance": None,
        "status": "rejected", "supports": [], "metadata": {},
    })
    save_session_state(state, db)
    loaded = load_session_state("session-a", db)
    assert loaded["api_key"] == "[REDACTED]"
    assert "runtime" not in loaded
    assert loaded["evidence"][1]["content"] == "[REDACTED .env content]"
