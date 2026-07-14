from streamlit.testing.v1 import AppTest


def _state(*, with_metrics: bool = True) -> dict:
    events = [
        {"event_id": "n", "run_id": "run", "session_id": "session", "turn_id": "turn",
         "event_type": "node", "name": "normalize_request", "status": "success", "duration_ms": 2.0,
         "started_at": "2026-01-01T00:00:00+00:00", "finished_at": "2026-01-01T00:00:01+00:00",
         "input_summary": "api_key=[REDACTED]", "output_summary": "ok", "error": None, "metadata": {}},
        {"event_id": "t", "run_id": "run", "session_id": "session", "turn_id": "turn",
         "event_type": "tool", "name": "read_text_file", "status": "failed", "duration_ms": 8.0,
         "started_at": "2026-01-01T00:00:00+00:00", "finished_at": "2026-01-01T00:00:01+00:00",
         "input_summary": "password=[REDACTED]", "output_summary": "", "error": "secret-error", "metadata": {}},
        {"event_id": "l", "run_id": "run", "session_id": "session", "turn_id": "turn",
         "event_type": "llm", "name": "generate_answer", "status": "failed", "duration_ms": 5.0,
         "started_at": "2026-01-01T00:00:00+00:00", "finished_at": "2026-01-01T00:00:01+00:00",
         "input_summary": "TOKEN=[REDACTED]", "output_summary": "", "error": "real-api-secret", "metadata": {}},
    ]
    metrics = {"run_id": "run", "event_count": 3, "total_duration_ms": 15.0, "node_count": 1,
               "tool_call_count": 1, "tool_success_count": 0, "tool_empty_count": 0,
               "tool_failed_count": 1, "tool_skipped_count": 0, "llm_call_count": 1,
               "llm_failed_count": 1, "fallback_used": True, "error_count": 2, "retry_count": 0,
               "slowest_event": {"event_type": "tool", "name": "read_text_file", "duration_ms": 8.0},
               "slowest_tool": {"event_type": "tool", "name": "read_text_file", "duration_ms": 8.0}}
    state = {"session_id": "session", "run_id": "run", "turn_id": "turn", "turn_index": 2,
             "messages": [{"role": "user", "content": "question"}, {"role": "assistant", "content": "answer"}],
             "pending_question": "", "awaiting_user_input": False, "investigation_plan": [], "evidence": [],
             "tool_results": [], "trace_events": events, "trace_summary": {"total_events": 3},
             "final_answer": "answer", "key_entities": []}
    if with_metrics:
        state["run_metrics"] = metrics
        state["session_metrics"] = {"run_count": 2, "runs": {"old": {**metrics, "run_id": "old"}, "run": metrics},
                                    "totals": {"total_duration_ms": 30, "tool_call_count": 2,
                                               "llm_call_count": 2, "error_count": 3}}
    return state


def _render(state: dict) -> AppTest:
    at = AppTest.from_file("streamlit_app.py", default_timeout=10)
    at.session_state["current_session_id"] = state.get("session_id")
    at.session_state["current_state"] = state
    return at.run()


def test_metrics_trace_failures_path_and_original_ui_are_rendered(monkeypatch) -> None:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    at = _render(_state())
    assert not at.exception
    assert any(tab.label == "运行观测" for tab in at.tabs)
    assert len(at.metric) >= 7
    labels = {metric.label for metric in at.metric}
    assert {"总耗时 (ms)", "工具调用", "LLM 调用", "降级回答", "引用验证"} <= labels
    assert any(expander.label.startswith("查看执行轨迹明细") for expander in at.expander)
    assert any("该事件记录了错误" in caption.value for caption in at.caption)
    assert any("normalize_request" in code.value for code in at.code)
    assert any(expander.label == "开发者数据（调试）· 执行轨迹与指标" for expander in at.expander)


def test_old_state_without_metrics_or_trace_degrades_safely(monkeypatch) -> None:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    state = _state(with_metrics=False); state["trace_events"] = []
    at = _render(state)
    assert not at.exception
    assert any("暂无本次运行指标" in info.value for info in at.info)
    assert any("暂无执行轨迹" in info.value for info in at.info)
    assert not any(metric.label == "总耗时 (ms)" for metric in at.metric)


def test_session_totals_and_trace_summary_do_not_leak_secrets(monkeypatch) -> None:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    at = _render(_state())
    visible = " ".join(str(element.value) for group in (at.markdown, at.caption, at.error, at.json, at.code) for element in group)
    assert "运行次数：2" in visible and "累计耗时：30.000 ms" in visible
    assert "secret-error" not in visible and "real-api-secret" not in visible
    assert "[REDACTED ERROR]" in visible
