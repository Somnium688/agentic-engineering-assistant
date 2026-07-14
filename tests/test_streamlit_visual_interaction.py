from streamlit.testing.v1 import AppTest


def _button(at: AppTest, label: str):
    return next(button for button in at.button if button.label == label)


def _state(*, waiting: bool = False, long_report: str = "诊断报告") -> dict:
    evidence = [
        {"citation_id": "E1", "status": "accepted", "source_type": "project",
         "source": "src/main.py", "locator": "line:1", "content": "已确认事实", "metadata": {}},
        {"citation_id": "E2", "status": "rejected", "source_type": "project",
         "source": "src/old.py", "locator": "line:2", "content": "无关内容",
         "metadata": {"rejection_reasons": ["相关度不足"]}},
    ]
    tools = [
        {"tool_name": "read_text_file", "status": "success", "duration_ms": 3,
         "parameters": {}, "matched_sources": ["src/main.py"], "error": None},
        {"tool_name": "search_vector_knowledge_base", "status": "skipped", "duration_ms": 1,
         "parameters": {}, "matched_sources": [], "content": "skipped: 项目证据充分", "error": None},
    ]
    event = {"event_type": "node", "name": "normalize_request", "status": "success",
             "duration_ms": 2, "input_summary": "输入", "output_summary": "输出", "error": None}
    metrics = {"event_count": 1, "total_duration_ms": 1200, "node_count": 1,
               "tool_call_count": 2, "llm_call_count": 1, "fallback_used": True, "error_count": 0}
    return {
        "session_id": "session", "turn_index": 1,
        "messages": [{"role": "user", "content": "解释代码结构"},
                     {"role": "assistant", "content": long_report}],
        "fault_category": "代码结构解释", "confidence": 0.8, "risk_level": "low",
        "needs_clarification": waiting, "awaiting_user_input": waiting,
        "missing_information": ["完整错误", "运行环境"] if waiting else [],
        "pending_question": "请补充运行信息" if waiting else "",
        "investigation_plan": [], "confirmed_facts": [], "eliminated_causes": [], "user_actions": [],
        "evidence": evidence, "tool_results": tools, "trace_events": [event],
        "run_metrics": metrics, "session_metrics": {"run_count": 1, "runs": {"run": metrics},
                                                       "totals": {"total_duration_ms": 1200}},
        "final_answer": long_report, "key_entities": [],
    }


def _render(state: dict, monkeypatch) -> AppTest:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    at = AppTest.from_file("streamlit_app.py", default_timeout=10)
    at.session_state["current_session_id"] = state.get("session_id")
    at.session_state["current_state"] = state
    return at.run()


def test_chinese_terms_tabs_and_two_summary_modes(monkeypatch) -> None:
    normal = _render(_state(), monkeypatch)
    assert not normal.exception
    assert [tab.label for tab in normal.tabs] == ["诊断详情", "证据与工具", "运行观测"]
    summary = next(info.value for info in normal.info if "任务类型：" in info.value)
    assert "当前状态：已完成（已降级）" in summary
    assert all(text in summary for text in ("证据 2 条", "工具 2 次", "耗时 1.20 秒", "引用验证：通过"))
    labels = {metric.label for metric in normal.metric}
    assert "降级回答" in labels
    visible = " ".join(
        str(item.value)
        for group in (normal.markdown, normal.caption, normal.info, normal.warning)
        for item in group
    )
    assert all(text in visible for text in ("调查计划", "已采纳证据", "已拒绝证据", "工具执行结果"))
    assert all(text not in visible for text in ("Investigation Plan", "Accepted Evidence", "Rejected Evidence"))

    waiting = _render(_state(waiting=True), monkeypatch)
    waiting_summary = next(info.value for info in waiting.info if info.value.startswith("等待补充｜"))
    assert waiting_summary == "等待补充｜缺少信息 2 项｜当前置信度 80%"
    assert all(text not in waiting_summary for text in ("证据", "工具", "耗时", " 0 "))


def test_new_session_examples_submit_directly_and_actions_are_disabled(monkeypatch) -> None:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    monkeypatch.setattr("src.utils.history_manager.save_run_outputs", lambda result: ("", ""))

    def fake_run(question: str, **kwargs) -> dict:
        return {
            "session_id": "example-session", "turn_index": 1,
            "messages": [{"role": "user", "content": question},
                         {"role": "assistant", "content": "示例诊断完成"}],
            "investigation_plan": [], "evidence": [], "tool_results": [], "trace_events": [],
            "final_answer": "示例诊断完成", "key_entities": [],
        }

    monkeypatch.setattr("src.agent.service.run_diagnosis", fake_run)
    at = AppTest.from_file("streamlit_app.py", default_timeout=10).run()
    assert not at.exception
    assert any("暂无历史会话" in info.value for info in at.info)
    assert _button(at, "恢复会话").disabled is True
    assert _button(at, "删除会话").disabled is True
    example_labels = {"排查项目启动失败", "处理模块缺失错误", "解释 V2 工作流", "定位会话恢复模块"}
    assert example_labels <= {button.label for button in at.button}

    _button(at, "处理模块缺失错误").click().run()
    assert not at.exception
    assert "ModuleNotFoundError" in at.session_state["current_state"]["messages"][0]["content"]
    assert at.session_state["analysis_running"] is False
    assert any(toast.value == "诊断已完成" for toast in at.toast)


def test_session_selection_enables_actions_and_delete_requires_confirmation(monkeypatch) -> None:
    row = {"session_id": "session-1", "turn_index": 1, "updated_at": "2026-07-14T10:00:00+08:00"}
    stored = _state()
    stored["session_id"] = "session-1"
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [row])
    monkeypatch.setattr("src.storage.session_store.load_session_state", lambda *args, **kwargs: stored)
    at = AppTest.from_file("streamlit_app.py", default_timeout=10).run()
    assert _button(at, "恢复会话").disabled is True
    assert _button(at, "删除会话").disabled is True

    at.selectbox[0].select("session-1").run()
    assert _button(at, "恢复会话").disabled is False
    assert _button(at, "删除会话").disabled is False
    _button(at, "删除会话").click().run()
    assert any("确认删除" in warning.value and "不可撤销" in warning.value for warning in at.warning)
    assert {"确认删除", "取消"} <= {button.label for button in at.button}
    _button(at, "取消").click().run()
    assert not any(button.label == "确认删除" for button in at.button)


def test_friendly_empty_states_and_long_first_report(monkeypatch) -> None:
    empty = _render({
        "session_id": "old", "messages": [], "investigation_plan": [], "evidence": [],
        "tool_results": [], "trace_events": [], "final_answer": "", "key_entities": [],
    }, monkeypatch)
    empty_text = " ".join(info.value for info in empty.info)
    assert all(text in empty_text for text in (
        "暂无证据", "暂无工具执行记录", "暂无本次运行指标", "暂无执行轨迹",
    ))

    long_report = "## 完整报告\n" + ("诊断内容\n" * 400) + "LONG_REPORT_END"
    long_view = _render(_state(long_report=long_report), monkeypatch)
    assistant = long_view.chat_message[1]
    assert "LONG_REPORT_END" not in assistant.markdown[0].value
    full = next(expander for expander in assistant.expander if expander.label == "查看本轮完整报告")
    assert any("LONG_REPORT_END" in item.value for item in full.markdown)
