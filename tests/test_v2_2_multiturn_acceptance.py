import sqlite3
from copy import deepcopy
from pathlib import Path

import pytest

from src.agent.service import resume_diagnosis, run_diagnosis
from src.evidence import filter_evidence, normalize_and_deduplicate_evidence, rank_evidence
from src.evidence.validation import validate_answer_evidence
from src.storage.session_store import delete_session, list_sessions, load_session_state


def _evidence(source: str, content: str, *, status: str = "unreviewed") -> dict:
    return {
        "evidence_id": f"id:{source}", "citation_id": "", "source_type": "project",
        "source": source, "locator": "line:1", "content": content, "relevance": None,
        "status": status, "supports": [],
        "metadata": {
            "tool_name": "read_text_file", "rejection_reasons": [],
            **({"tool_failed": True} if status == "rejected" else {}),
        },
    }


class AcceptanceWorkflow:
    """Deterministic workflow double exercising the production session/evidence contracts."""

    def invoke(self, state: dict) -> dict:
        text = state["current_user_input"]
        turn = state["turn_index"]
        symptoms = list(state.get("accumulated_symptoms", []))
        environment = deepcopy(state.get("accumulated_environment", {}))
        facts = list(state.get("confirmed_facts", []))
        actions = list(state.get("user_actions", []))
        eliminated = list(state.get("eliminated_causes", []))

        if "无法开机" in text and "无法开机" not in symptoms:
            symptoms.append("无法开机")
        if "E42" in text and "E42" not in symptoms:
            symptoms.append("E42")
        if "工业控制器" in text:
            environment["device_type"] = "工业控制器"
        if "Windows" in text:
            environment["os"] = "Windows"
        if "已检查依赖" in text:
            actions.append("检查依赖")
            eliminated.append("依赖缺失")
        if "配置文件不存在" in text:
            actions.append("检查配置文件")
            facts.append("配置文件不存在")

        if turn == 1:
            return {
                **state, "accumulated_symptoms": symptoms, "accumulated_environment": environment,
                "needs_clarification": True, "clarification_question": "请补充设备类型和具体现象。",
                "missing_information": ["设备类型", "具体现象"], "final_answer": "请补充设备类型和具体现象。",
            }

        evidence = [item for item in state.get("evidence", []) if item.get("source_type") != "user"]
        additions = {
            2: [_evidence("device.log", "工业控制器无法开机")],
            3: [_evidence("error_codes.md", "E42 表示配置加载失败"),
                _evidence("old.log", "旧 rejected 内容不得使用", status="rejected")],
            4: [_evidence("config.example", "配置文件是启动必需项")],
            5: [],
        }
        evidence.extend(additions.get(turn, []))
        evidence = normalize_and_deduplicate_evidence(evidence)
        evidence = filter_evidence(evidence, query=text)
        evidence = rank_evidence(evidence)
        accepted = [item for item in evidence if item["status"] == "accepted"]
        citation = accepted[0]["citation_id"] if accepted else None
        answer = (
            f"## 已确认事实\n- 当前诊断证据 [{citation}]\n\n"
            "## 可能原因\n可能与配置加载有关。\n\n"
            f"## 证据来源\n- [{citation}] {accepted[0]['source']}"
        ) if citation else "现有证据不足，仍需补充。"
        return {
            **state, "accumulated_symptoms": symptoms, "accumulated_environment": environment,
            "confirmed_facts": list(dict.fromkeys(facts)), "user_actions": list(dict.fromkeys(actions)),
            "eliminated_causes": list(dict.fromkeys(eliminated)), "evidence": evidence,
            "needs_clarification": False, "clarification_question": "", "missing_information": [],
            "final_answer": answer,
        }


@pytest.fixture
def workflow(monkeypatch) -> AcceptanceWorkflow:
    value = AcceptanceWorkflow()
    monkeypatch.setattr("src.agent.service.get_compiled_workflow", lambda version="v2": value)
    return value


def test_four_turn_session_restore_evidence_feedback_and_run_chain(tmp_path: Path, workflow) -> None:
    db = tmp_path / "sessions.db"
    first = run_diagnosis("设备坏了怎么办", session_id="three-plus", persist=True, session_store_path=db)
    second = resume_diagnosis("three-plus", "工业控制器无法开机", session_store_path=db)
    third = resume_diagnosis("three-plus", "Windows 环境错误码 E42", session_store_path=db)

    assert [first["turn_index"], second["turn_index"], third["turn_index"]] == [1, 2, 3]
    assert {first["session_id"], second["session_id"], third["session_id"]} == {"three-plus"}
    assert first["pending_question"] and second["pending_question"] == ""
    assert second["awaiting_user_input"] is False
    assert third["accumulated_symptoms"] == ["无法开机", "E42"]
    assert third["accumulated_environment"] == {"device_type": "工业控制器", "os": "Windows"}

    restored = load_session_state("three-plus", db)
    assert len(restored["messages"]) == 6
    fourth = resume_diagnosis("three-plus", "已检查依赖，问题仍存在", session_store_path=db)
    assert fourth["turn_index"] == 4
    assert fourth["previous_run_id"] == third["run_id"]
    assert "检查依赖" in fourth["user_actions"]
    assert "依赖缺失" in fourth["eliminated_causes"]
    assert fourth["accumulated_symptoms"] == third["accumulated_symptoms"]

    fifth = resume_diagnosis("three-plus", "已确认配置文件不存在", session_store_path=db)
    assert "配置文件不存在" in fifth["confirmed_facts"]
    assert "检查配置文件" in fifth["user_actions"]
    assert "依赖缺失" in fifth["eliminated_causes"]
    assert [item["citation_id"] for item in fifth["evidence"]] == [
        f"E{index}" for index in range(1, len(fifth["evidence"]) + 1)
    ]
    assert any(item["status"] == "rejected" for item in fifth["evidence"])
    assert "旧 rejected 内容不得使用" not in fifth["final_answer"]
    validation = validate_answer_evidence(
        final_answer=fifth["final_answer"], evidence=fifth["evidence"], top_k=fifth["evidence_top_k"],
    )
    assert validation["valid"], validation["errors"]
    assert len(load_session_state("three-plus", db)["messages"]) == 10


def test_session_isolation_delete_and_non_sqlite_history_survives(tmp_path: Path, workflow) -> None:
    db = tmp_path / "sessions.db"
    history = tmp_path / "history.jsonl"; report = tmp_path / "report.md"
    history.write_text("legacy history\n", encoding="utf-8")
    report.write_text("legacy report\n", encoding="utf-8")
    run_diagnosis("设备坏了怎么办", session_id="one", persist=True, session_store_path=db)
    run_diagnosis("另一个问题", session_id="two", persist=True, session_store_path=db)
    resume_diagnosis("one", "工业控制器无法开机", session_store_path=db)

    assert load_session_state("two", db)["turn_index"] == 1
    assert load_session_state("two", db)["messages"][0]["content"] == "另一个问题"
    assert delete_session("one", db) is True
    assert [row["session_id"] for row in list_sessions(db_path=db)] == ["two"]
    assert load_session_state("two", db)["session_id"] == "two"
    assert history.read_text(encoding="utf-8") == "legacy history\n"
    assert report.read_text(encoding="utf-8") == "legacy report\n"


def test_missing_corrupt_future_schema_and_failed_resume_do_not_damage_sessions(tmp_path: Path, workflow, monkeypatch) -> None:
    db = tmp_path / "sessions.db"
    saved = run_diagnosis("设备坏了怎么办", session_id="safe", persist=True, session_store_path=db)
    with pytest.raises(KeyError, match="Session not found"):
        resume_diagnosis("missing", "next", session_store_path=db)
    assert [row["session_id"] for row in list_sessions(db_path=db)] == ["safe"]

    corrupt = tmp_path / "corrupt.db"; corrupt.write_bytes(b"not sqlite")
    with pytest.raises(sqlite3.DatabaseError):
        load_session_state("anything", corrupt)

    future = tmp_path / "future.db"
    from src.storage.session_store import init_session_store
    init_session_store(future)
    with sqlite3.connect(future) as connection:
        connection.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("future", "run", 1, "9.0", '{"session_id":"future","schema_version":"9.0"}', "now", "now"),
        )
    with pytest.raises(ValueError, match="Unsupported future schema_version"):
        load_session_state("future", future)

    class FailingWorkflow:
        def invoke(self, state: dict) -> dict:
            raise RuntimeError("LLM failed after restore")

    monkeypatch.setattr("src.agent.service.get_compiled_workflow", lambda version="v2": FailingWorkflow())
    with pytest.raises(RuntimeError, match="LLM failed after restore"):
        resume_diagnosis("safe", "fourth", session_store_path=db)
    unchanged = load_session_state("safe", db)
    assert unchanged["run_id"] == saved["run_id"]
    assert unchanged["turn_index"] == 1


def test_store_failure_returns_completed_result_without_fake_session(tmp_path: Path, workflow) -> None:
    invalid_db = tmp_path / "directory"
    invalid_db.mkdir()
    result = run_diagnosis("设备坏了怎么办", persist=True, session_store_path=invalid_db)
    assert result["final_answer"]
    assert result["errors"][-1]["error_type"] == "session_store_error"
    assert not (invalid_db / "sessions").exists()
