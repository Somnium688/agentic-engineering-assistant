import json
from datetime import datetime, timedelta

from streamlit.testing.v1 import AppTest


FORMATTED_EVIDENCE = """# Markdown 标题

```mermaid
graph TD
    A --> B
```

<table><tr><td>HTML 内容</td></tr></table>

| 字段 | 说明 |
| --- | --- |
| workflow | **工作流** |

> 引用 [项目文档](https://example.com) 与 `inline_code`
"""


def _state() -> dict:
    return {
        "session_id": "session-current", "turn_index": 2,
        "messages": [{"role": "user", "content": "解释当前项目的超长历史会话标题用于测试截断"},
                     {"role": "assistant", "content": "诊断报告"}],
        "fault_category": "代码结构解释", "confidence": 0.9, "risk_level": "low",
        "investigation_plan": [{
            "step_id": "step_1", "objective": "读取工作流入口", "tool_name": "read_text_file",
            "status": "done", "parameters": {"file_path": "src/graph/workflow.py", "encoding": "utf-8"},
            "result_summary": "完整执行结果只应出现在折叠详情",
        }],
        "confirmed_facts": [], "eliminated_causes": [], "user_actions": [],
        "evidence": [{
            "citation_id": "E1", "status": "accepted", "source_type": "project",
            "source": "docs/evidence_pipeline.md", "locator": "lines:1-20", "content": FORMATTED_EVIDENCE,
            "relevance": 0.91, "rank_score": 130.0,
            "metadata": {"rank_score": 130.0, "origin": "search_code_files"},
        }],
        "tool_results": [], "trace_events": [], "final_answer": "诊断报告", "key_entities": [],
    }


def _render(state: dict, monkeypatch) -> AppTest:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    at = AppTest.from_file("streamlit_app.py", default_timeout=10)
    at.session_state["current_session_id"] = state["session_id"]
    at.session_state["current_state"] = state
    return at.run()


def test_evidence_card_uses_plain_text_and_moves_ranking_to_more_info(monkeypatch) -> None:
    at = _render(_state(), monkeypatch)
    assert not at.exception

    summary = next(text.value for text in at.text if "Markdown 标题" in text.value)
    assert all(fragment in summary for fragment in ("graph TD", "HTML 内容", "workflow", "工作流", "项目文档", "inlinecode"))
    assert all(marker not in summary for marker in ("```", "<table>", "</td>", "|", "**", "[项目文档]", "# "))
    assert len(summary) <= 320
    assert not any("Markdown 标题" in markdown.value for markdown in at.markdown)

    more_info = next(expander for expander in at.expander if expander.label == "更多信息 · E1")
    more_json = " ".join(str(item.value) for item in more_info.json)
    assert all(field in more_json for field in ("relevance", "rank_score", "metadata", "source_type"))
    assert "content" not in more_json and "Markdown 标题" not in more_json

    developer = next(
        expander for expander in at.expander
        if expander.label == "开发者数据（调试）· 证据与工具执行结果"
    )
    developer_data = json.loads(developer.json[0].value)
    original_content = developer_data["evidence"][0]["content"]
    assert "Markdown 标题" in original_content and "```mermaid" in original_content


def test_plan_card_defaults_to_target_fields_and_folds_parameters_and_result(monkeypatch) -> None:
    at = _render(_state(), monkeypatch)
    visible_markdown = " ".join(item.value for item in at.markdown)
    visible_captions = " ".join(item.value for item in at.caption)
    assert "步骤：step_1" in visible_markdown
    assert all(text in visible_captions for text in (
        "目标：读取工作流入口", "工具：read_text_file", "目标文件：src/graph/workflow.py", "已完成",
    ))
    assert "完整执行结果只应出现在折叠详情" not in visible_markdown
    detail = next(expander for expander in at.expander if expander.label == "查看步骤详情 · step_1")
    detail_data = json.loads(detail.json[0].value)
    assert detail_data["parameters"] == {"file_path": "src/graph/workflow.py", "encoding": "utf-8"}
    assert detail_data["result"]["result_summary"] == "完整执行结果只应出现在折叠详情"

    developer_labels = [item.label for item in at.expander if item.label.startswith("开发者数据（调试）")]
    assert len(developer_labels) == 3
    debug_notes = [caption.value for caption in at.caption if "仅用于调试" in caption.value]
    assert len(debug_notes) >= 3


def test_history_title_is_short_and_today_uses_time_only(monkeypatch) -> None:
    now = datetime.now().astimezone().replace(microsecond=0)
    yesterday = now - timedelta(days=1)
    rows = [
        {"session_id": "session-current", "turn_index": 2, "updated_at": now.isoformat()},
        {"session_id": "session-old", "turn_index": 1, "updated_at": yesterday.isoformat()},
    ]
    states = {
        "session-current": _state(),
        "session-old": {
            **_state(), "session_id": "session-old", "turn_index": 1,
            "messages": [{"role": "user", "content": "另一个同样非常长的历史会话标题用于测试日期"},
                         {"role": "assistant", "content": "旧报告"}],
        },
    }
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: rows)
    monkeypatch.setattr(
        "src.storage.session_store.load_session_state",
        lambda session_id, **kwargs: states[session_id],
    )
    at = AppTest.from_file("streamlit_app.py", default_timeout=10)
    at.session_state["current_session_id"] = "session-current"
    at.session_state["current_state"] = states["session-current"]
    at = at.run()
    options = [str(option) for option in at.selectbox[0].options]
    current_option = next(option for option in options if option.startswith("✓ "))
    old_option = next(option for option in options if not option.startswith("✓ "))
    current_title = current_option.removeprefix("✓ ").split(" · ", 1)[0]
    assert len(current_title) <= 16
    assert now.strftime("%H:%M") in current_option and now.strftime("%m-%d") not in current_option
    assert yesterday.strftime("%m-%d %H:%M") in old_option
