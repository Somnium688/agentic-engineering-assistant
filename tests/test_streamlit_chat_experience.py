from streamlit.testing.v1 import AppTest


def _render(state: dict, monkeypatch) -> AppTest:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    at = AppTest.from_file("streamlit_app.py", default_timeout=10)
    at.session_state["current_session_id"] = state.get("session_id")
    at.session_state["current_state"] = state
    return at.run()


def _base(messages: list[dict], *, turn_index: int = 1) -> dict:
    return {
        "session_id": "session-full-id", "turn_index": turn_index, "messages": messages,
        "investigation_plan": [], "evidence": [], "tool_results": [], "trace_events": [],
        "pending_question": "", "awaiting_user_input": False, "missing_information": [],
        "final_answer": messages[-1].get("content", "") if messages else "", "key_entities": [],
    }


def test_first_turn_shows_complete_report_and_page_intro(monkeypatch) -> None:
    report = "## 问题判断\n完整首轮报告 [E1]\n\n```powershell\npython -m src.main\n```"
    state = _base([
        {"role": "user", "content": "项目启动失败", "turn_id": "t1"},
        {"role": "assistant", "content": report, "turn_id": "t1"},
    ])
    at = _render(state, monkeypatch)
    assert not at.exception
    assert any("基于 LangGraph、RAG 和多轮证据链" in caption.value for caption in at.caption)
    assistant = at.chat_message[1]
    assert report in assistant.markdown[0].value
    assert not any(expander.label == "查看本轮完整报告" for expander in assistant.expander)


def test_second_turn_defaults_to_incremental_update_and_keeps_full_report(monkeypatch) -> None:
    second_report = "## 问题判断\n第二轮完整工程报告 UNIQUE_FULL_REPORT\n\n## 建议排查步骤\n1. 重新运行命令 [E2]"
    state = _base([
        {"role": "user", "content": "项目启动失败", "turn_id": "t1"},
        {"role": "assistant", "content": "首轮完整报告", "turn_id": "t1"},
        {"role": "user", "content": "补充：Python 3.11", "turn_id": "t2"},
        {"role": "assistant", "content": second_report, "turn_id": "t2"},
    ], turn_index=2)
    state.update({
        "confirmed_facts": ["Python 3.11"], "eliminated_causes": ["不是 Python 版本过低"],
        "analysis": "判断从环境未知更新为依赖加载问题。",
    })
    at = _render(state, monkeypatch)
    assert not at.exception
    assistant = at.chat_message[3]
    summary = " ".join(item.value for item in assistant.markdown[:2])
    assert "本轮诊断更新" in summary
    assert all(label in summary for label in ("新增信息", "新确认事实", "已排除原因", "判断变化", "下一步建议"))
    assert "补充：Python 3.11" in summary and "不是 Python 版本过低" in summary
    assert "UNIQUE_FULL_REPORT" not in summary
    full = next(expander for expander in assistant.expander if expander.label == "查看本轮完整报告")
    assert any("UNIQUE_FULL_REPORT" in item.value for item in full.markdown)


def test_clarification_has_one_primary_panel_without_assistant_duplicate(monkeypatch) -> None:
    state = _base([
        {"role": "user", "content": "启动失败", "turn_id": "t1"},
        {"role": "assistant", "content": "请补充 Python 版本", "turn_id": "t1"},
    ])
    state.update({
        "awaiting_user_input": True, "needs_clarification": True,
        "pending_question": "请补充 Python 版本", "clarification_question": "请补充 Python 版本",
        "missing_information": ["Python 版本"],
    })
    at = _render(state, monkeypatch)
    assert not at.exception
    assert len(at.chat_message) == 1  # user message only; assistant prompt is not repeated
    assert sum(warning.value == "需要补充信息" for warning in at.warning) == 1
    assert sum("等待补充｜" in info.value for info in at.info) == 1  # top diagnostic summary only
    assert any("Python 版本" in item.value for item in at.markdown)
    assert any("请在下方输入框" in caption.value for caption in at.caption)


def test_session_label_and_current_status_use_first_question(monkeypatch) -> None:
    row = {"session_id": "full-session-id", "turn_index": 3, "updated_at": "2026-07-13T14:54:00+08:00"}
    stored = _base([
        {"role": "user", "content": "项目启动失败", "turn_id": "t1"},
        {"role": "assistant", "content": "report", "turn_id": "t1"},
    ], turn_index=3)
    stored["session_id"] = "full-session-id"
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [row])
    monkeypatch.setattr("src.storage.session_store.load_session_state", lambda *args, **kwargs: stored)
    at = AppTest.from_file("streamlit_app.py", default_timeout=10)
    at.session_state["current_session_id"] = "full-session-id"
    at.session_state["current_state"] = stored
    at = at.run()
    assert not at.exception
    assert any("项目启动失败" in str(option) and "第3轮" in str(option) and "14:54" in str(option)
               for option in at.selectbox[0].options)
    assert any(str(option).startswith("✓ ") for option in at.selectbox[0].options)
    assert any(item.value == "**当前会话**" for item in at.markdown)
    assert any("项目启动失败｜第3轮" in item.value for item in at.caption)
    detail = next(expander for expander in at.expander if expander.label == "会话详情")
    assert any("full-session-id" in caption.value for caption in detail.caption)
    assert all("full-session-id" not in str(option) for option in at.selectbox[0].options)


def test_old_state_without_turn_metadata_degrades_safely(monkeypatch) -> None:
    state = _base([
        {"role": "user", "content": "旧问题"},
        {"role": "assistant", "content": "旧版完整回答"},
        {"role": "user", "content": "旧补充"},
        {"role": "assistant", "content": "旧版第二轮回答"},
    ], turn_index=2)
    at = _render(state, monkeypatch)
    assert not at.exception
    assert "旧版完整回答" in at.chat_message[1].markdown[0].value
    assert "本轮诊断更新" in at.chat_message[3].markdown[0].value
    assert any(expander.label == "查看本轮完整报告" for expander in at.chat_message[3].expander)


def test_new_session_shows_example_questions(monkeypatch) -> None:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    at = AppTest.from_file("streamlit_app.py", default_timeout=10).run()
    assert not at.exception
    visible = " ".join(item.value for item in at.markdown)
    assert "示例问题" in visible
    labels = {button.label for button in at.button}
    assert {"排查项目启动失败", "处理模块缺失错误", "解释 V2 工作流", "定位会话恢复模块"} <= labels
