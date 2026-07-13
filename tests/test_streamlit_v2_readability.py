from pathlib import Path

from streamlit.testing.v1 import AppTest


def _rich_state() -> dict:
    return {
        "session_id": "session", "turn_index": 1,
        "messages": [{"role": "user", "content": "question"}, {"role": "assistant", "content": "answer"}],
        "investigation_plan": [{
            "step_id": "step_1", "objective": "读取项目配置", "tool_name": "read_text_file",
            "status": "done", "result_summary": "读取完成 " + "x" * 500,
            "parameters": {"file_path": ".env"},
        }],
        "evidence": [
            {"evidence_id": "a", "citation_id": "E1", "status": "accepted", "source_type": "project",
             "source": "src/main.py", "locator": "lines:1-4", "content": "safe accepted content " + "a" * 500,
             "relevance": None, "rank_score": 125.0, "metadata": {}},
            {"evidence_id": "r", "citation_id": "E2", "status": "rejected", "source_type": "project",
             "source": ".env", "locator": "line:1", "content": "API_KEY=real-secret-value",
             "relevance": 0.1, "metadata": {"rank_score": 5.0, "rejection_reasons": ["below_threshold"]}},
        ],
        "tool_results": [
            {"tool_name": "read_text_file", "status": "success", "duration_ms": 1.2,
             "parameters": {"file_path": "C:\\Users\\Dream\\secret\\config.py"},
             "matched_sources": ["src/main.py"], "content": "ok", "error": None},
            {"tool_name": "search_code_files", "status": "empty", "duration_ms": 2,
             "parameters": {"keyword": "missing"}, "matched_sources": [], "content": "none", "error": None},
            {"tool_name": "search_vector_knowledge_base", "status": "skipped", "duration_ms": 0.1,
             "parameters": {"query": "local"}, "matched_sources": [],
             "content": "vector RAG skipped: sufficient_project_evidence", "error": None},
            {"tool_name": "read_text_file", "status": "failed", "duration_ms": 3.4,
             "parameters": {"api_key": "real-api-key"}, "matched_sources": [], "content": "",
             "error": {"error_type": "permission_error", "message": "password=real-password"}},
        ],
        "needs_clarification": True, "missing_information": ["完整错误信息"],
        "clarification_question": "请补充", "pending_question": "请补充完整错误信息",
        "awaiting_user_input": True, "trace_events": [], "run_metrics": {}, "session_metrics": {},
        "final_answer": "answer", "key_entities": [],
    }


def _visible(at: AppTest) -> str:
    groups = (at.markdown, at.caption, at.info, at.warning, at.error, at.json)
    return " ".join(str(element.value) for group in groups for element in group)


def test_v2_summaries_sections_statuses_raw_data_and_redaction(monkeypatch) -> None:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    at = AppTest.from_file("streamlit_app.py", default_timeout=10)
    at.session_state["current_session_id"] = "session"
    at.session_state["current_state"] = _rich_state()
    at = at.run()
    assert not at.exception

    labels = {item.label for item in at.expander}
    assert {
        "V2 调查计划", "V2 调查计划 · 查看原始数据",
        "V2 结构化证据", "V2 结构化证据 · 查看原始数据",
        "V2 工具执行状态", "V2 工具执行状态 · 查看原始数据",
        "V2 信息完整性", "V2 信息完整性 · 查看原始数据",
    } <= labels
    visible = _visible(at)
    assert "step_1" in visible and "读取项目配置" in visible and "read_text_file" in visible
    assert "Accepted Evidence（1）" in visible and "Rejected Evidence（1）" in visible
    assert "E1" in visible and "lines:1-4" in visible and "rank_score：125.0" in visible
    assert "E2" in visible and "below_threshold" in visible
    assert all(status in visible for status in ("success", "empty", "skipped", "failed"))
    assert "sufficient_project_evidence" in visible and "permission_error" in visible
    assert "needs_clarification：是" in visible and "awaiting_user_input：是" in visible
    assert len(at.json) >= 4
    assert "real-secret-value" not in visible
    assert "real-api-key" not in visible and "real-password" not in visible
    assert "C:\\Users\\Dream" not in visible and "[LOCAL_PATH]" in visible


def test_old_malformed_v2_state_degrades_to_empty_summaries(monkeypatch) -> None:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    at = AppTest.from_file("streamlit_app.py", default_timeout=10)
    at.session_state["current_session_id"] = "old"
    at.session_state["current_state"] = {
        "session_id": "old", "messages": [], "investigation_plan": {"legacy": True},
        "evidence": None, "tool_results": "legacy", "trace_events": [],
    }
    at = at.run()
    assert not at.exception
    visible = _visible(at)
    assert "暂无调查计划" in visible
    assert "Accepted Evidence（0）" in visible and "Rejected Evidence（0）" in visible
    assert "暂无工具执行记录" in visible


def test_failed_submission_and_refresh_clear_running_spinner(tmp_path: Path, monkeypatch) -> None:
    db = tmp_path / "sessions.db"
    monkeypatch.setenv("AGENT_SESSION_STORE_PATH", str(db))
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    monkeypatch.setattr("src.agent.service.run_diagnosis", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("boom")))
    at = AppTest.from_file("streamlit_app.py", default_timeout=10).run()
    at.chat_input[0].set_value("trigger failure").run()
    assert not at.exception
    assert at.session_state["analysis_running"] is False
    assert any("Agent 运行失败" in error.value for error in at.error)
    assert len(at.get("spinner")) == 0

    at.session_state["analysis_running"] = True
    at.run()
    assert at.session_state["analysis_running"] is False
    assert len(at.get("spinner")) == 0

