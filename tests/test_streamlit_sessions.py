from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.storage.session_store import list_sessions, load_session_state


class _Workflow:
    def invoke(self, state: dict) -> dict:
        first_turn = state.get("turn_index") == 1
        return {
            **state,
            "final_answer": "请补充 Python 版本。" if first_turn else f"已收到补充：{state['user_question']}",
            "needs_clarification": first_turn,
            "clarification_question": "请补充 Python 版本。" if first_turn else "",
            "missing_information": ["Python 版本"] if first_turn else [],
            "investigation_plan": [{"step": 1}],
            "evidence": [],
            "tool_results": [],
        }


@pytest.fixture
def app(tmp_path: Path, monkeypatch) -> tuple[AppTest, Path]:
    db = tmp_path / "sessions.db"
    monkeypatch.setenv("AGENT_SESSION_STORE_PATH", str(db))
    monkeypatch.setattr("src.agent.service.get_compiled_workflow", lambda version="v2": _Workflow())
    monkeypatch.setattr("src.utils.history_manager.save_run_outputs", lambda result: ("", ""))
    at = AppTest.from_file("streamlit_app.py", default_timeout=10).run()
    assert not at.exception
    return at, db


def _submit(at: AppTest, text: str) -> AppTest:
    at.chat_input[0].set_value(text).run()
    assert not at.exception
    assert at.session_state["analysis_running"] is False
    return at


def _button(at: AppTest, label: str):
    return next(button for button in at.button if button.label == label)


def test_new_session_first_question_second_turn_and_session_id_stays_same(app) -> None:
    at, db = app
    assert at.session_state["current_session_id"] is None
    _submit(at, "启动失败")

    session_id = at.session_state["current_session_id"]
    assert session_id
    assert at.session_state["current_state"]["turn_index"] == 1
    assert sum("需要补充信息" in warning.value for warning in at.warning) == 1
    assert any("Python 版本" in item.value for item in at.markdown)
    assert len(list_sessions(db_path=db)) == 1

    _submit(at, "Python 3.11")
    assert at.session_state["current_session_id"] == session_id
    assert at.session_state["current_state"]["turn_index"] == 2
    assert any("运行次数：2" in item.value for item in at.markdown)
    assert any(tab.label == "运行观测" for tab in at.tabs)
    assert [message["role"] for message in load_session_state(session_id, db)["messages"]] == [
        "user", "assistant", "user", "assistant",
    ]


def test_restore_displays_all_messages_and_delete_returns_to_new_session(app) -> None:
    at, db = app
    _submit(at, "会话一")
    session_id = at.session_state["current_session_id"]
    _button(at, "新建会话").click().run()
    assert at.session_state["current_session_id"] is None
    assert at.session_state["analysis_running"] is False

    at.selectbox[0].select(session_id).run()
    _button(at, "恢复会话").click().run()
    assert at.session_state["current_session_id"] == session_id
    contents = [message.markdown[0].value for message in at.chat_message]
    assert "会话一" in contents
    assert sum("需要补充信息" in warning.value for warning in at.warning) == 1
    assert any("Python 版本" in item.value for item in at.markdown)

    at.selectbox[0].select(session_id).run()
    _button(at, "删除会话").click().run()
    assert _button(at, "确认删除")
    _button(at, "确认删除").click().run()
    assert at.session_state["current_session_id"] is None
    assert list_sessions(db_path=db) == []


def test_different_sessions_are_isolated(app) -> None:
    at, db = app
    _submit(at, "第一个问题")
    first_id = at.session_state["current_session_id"]
    _button(at, "新建会话").click().run()
    _submit(at, "第二个问题")
    second_id = at.session_state["current_session_id"]

    assert first_id != second_id
    assert len(list_sessions(db_path=db)) == 2
    assert load_session_state(first_id, db)["messages"][0]["content"] == "第一个问题"
    assert load_session_state(second_id, db)["messages"][0]["content"] == "第二个问题"


def test_full_refresh_restore_fourth_turn_second_session_and_delete_flow(app) -> None:
    at, db = app
    _submit(at, "设备坏了怎么办")
    first_id = at.session_state["current_session_id"]
    _submit(at, "工业控制器无法开机")
    _submit(at, "Windows 环境错误码 E42")
    assert at.session_state["current_state"]["turn_index"] == 3

    refreshed = AppTest.from_file("streamlit_app.py", default_timeout=10).run()
    assert refreshed.session_state["current_session_id"] is None
    refreshed.selectbox[0].select(first_id).run()
    _button(refreshed, "恢复会话").click().run()
    assert len(refreshed.chat_message) == 6
    _submit(refreshed, "已检查依赖，问题仍存在")
    assert refreshed.session_state["current_session_id"] == first_id
    assert refreshed.session_state["current_state"]["turn_index"] == 4

    _button(refreshed, "新建会话").click().run()
    _submit(refreshed, "第二个独立问题")
    second_id = refreshed.session_state["current_session_id"]
    assert second_id != first_id
    refreshed.selectbox[0].select(first_id).run()
    _button(refreshed, "删除会话").click().run()
    _button(refreshed, "确认删除").click().run()

    assert refreshed.session_state["current_session_id"] == second_id
    assert load_session_state(second_id, db)["messages"][0]["content"] == "第二个独立问题"
    assert [row["session_id"] for row in list_sessions(db_path=db)] == [second_id]
