from streamlit.testing.v1 import AppTest


def _evidence(index: int, status: str = "accepted", reason: str | None = None) -> dict:
    metadata = {"rank_score": 200 - index}
    if reason:
        metadata["rejection_reasons"] = [reason]
    return {
        "evidence_id": f"id-{index}", "citation_id": f"E{index}", "status": status,
        "source_type": "project", "source": f"src/file_{index}.py", "locator": f"line:{index}",
        "content": f"evidence content {index}", "relevance": None, "metadata": metadata,
    }


def _tool(name: str, status: str, duration: float, *, reason: str = "") -> dict:
    return {
        "tool_name": name, "status": status, "duration_ms": duration,
        "parameters": {"file_path": f"src/{name}.py"}, "matched_sources": [f"src/{name}.py"],
        "content": f"vector RAG skipped: {reason}" if status == "skipped" else "ok",
        "error": {"error_type": "tool_error", "message": "safe"} if status == "failed" else None,
    }


def _state(*, waiting: bool = False) -> dict:
    accepted = [_evidence(index) for index in range(1, 9)]
    rejected = [
        _evidence(9, "rejected", "below_relevance_threshold"),
        _evidence(10, "rejected", "below_relevance_threshold"),
        _evidence(11, "rejected", "explicit_entity_not_matched"),
    ]
    tools = [
        _tool("fast_success", "success", 1),
        _tool("slow_success", "success", 99),
        _tool("empty_search", "empty", 2),
        _tool("skipped_vector", "skipped", 0.1, reason="sufficient_project_evidence"),
        _tool("failed_reader", "failed", 4),
    ]
    events = [{
        "event_id": "node-1", "run_id": "run", "session_id": "session", "turn_id": "turn",
        "event_type": "node", "name": "normalize_request", "status": "success", "duration_ms": 3,
        "started_at": "2026-01-01", "finished_at": "2026-01-01", "input_summary": "safe",
        "output_summary": "safe", "error": None, "metadata": {},
    }]
    metrics = {
        "run_id": "run", "event_count": 1, "total_duration_ms": 2400, "node_count": 7,
        "tool_call_count": 5, "llm_call_count": 1, "fallback_used": True, "error_count": 1,
    }
    return {
        "session_id": "session", "turn_index": 3,
        "messages": [{"role": "user", "content": "解释代码结构"}, {"role": "assistant", "content": "report"}],
        "fault_category": "代码结构解释", "confidence": 0.8, "risk_level": "low",
        "needs_clarification": waiting, "awaiting_user_input": waiting,
        "pending_question": "请补充完整错误" if waiting else "",
        "missing_information": ["完整错误信息"] if waiting else [],
        "investigation_plan": [{"step_id": "step_1", "objective": "读取工作流", "tool_name": "read_text_file",
                                "status": "done", "result_summary": "读取完成"}],
        "confirmed_facts": ["workflow.py 定义工作流"], "eliminated_causes": ["不是依赖安装问题"],
        "user_actions": ["已阅读 README"], "evidence": accepted + rejected,
        "tool_results": [] if waiting else tools, "trace_events": events,
        "run_metrics": metrics, "session_metrics": {"run_count": 3, "runs": {"run": metrics},
                                                        "totals": {"total_duration_ms": 5000}},
        "final_answer": "report", "key_entities": [],
    }


def _render(state: dict, monkeypatch) -> AppTest:
    monkeypatch.setattr("src.storage.session_store.list_sessions", lambda **kwargs: [])
    at = AppTest.from_file("streamlit_app.py", default_timeout=10)
    at.session_state["current_session_id"] = state.get("session_id")
    at.session_state["current_state"] = state
    return at.run()


def _visible(at: AppTest) -> str:
    return " ".join(str(element.value) for group in (at.markdown, at.caption, at.info, at.warning, at.error, at.code)
                    for element in group)


def test_tabs_diagnostic_fields_evidence_density_tools_and_observability(monkeypatch) -> None:
    at = _render(_state(), monkeypatch)
    assert not at.exception
    assert [tab.label for tab in at.tabs] == ["诊断详情", "证据与工具", "运行观测"]

    metrics = {item.label: item.value for item in at.metric}
    assert metrics["当前任务类型"] == "代码结构解释"
    assert metrics["当前置信度"] == "80%"
    assert metrics["风险等级"] == "low"
    assert metrics["总耗时 (ms)"] == "2400.000"
    assert metrics["节点数"] == "7" and metrics["工具调用"] == "5"
    assert metrics["降级回答"] == "是" and metrics["错误数"] == "1"

    visible = _visible(at)
    assert "任务类型：代码结构解释｜当前状态：已完成（含异常）｜证据 11 条" in visible
    assert "工具 5 次｜耗时 2.40 秒｜引用验证：通过" in visible
    assert all(text in visible for text in (
        "step_1", "读取工作流", "workflow.py 定义工作流", "不是依赖安装问题", "已阅读 README",
    ))
    assert "已采纳证据：8 条" in visible and "默认展示前 6 条 · 6 条" in visible
    assert "已拒绝证据：3 条" in visible
    assert "below_relevance_threshold × 2" in visible
    assert "成功：2 ｜ 无结果：1 ｜ 已跳过：1 ｜ 失败：1" in visible
    assert "sufficient_project_evidence" in visible and "tool_error" in visible
    assert "运行次数：3" in visible and "累计耗时：5000.000 ms" in visible
    assert "normalize_request" in visible

    expanders = {item.label: item for item in at.expander}
    assert "显示全部已采纳证据（8）" in expanders
    assert any("E7" in item.value for item in expanders["显示全部已采纳证据（8）"].markdown)
    assert "查看已拒绝证据（3）" in expanders
    assert "查看全部工具调用（5）" in expanders
    assert any(label.startswith("查看执行轨迹明细") for label in expanders)
    assert "查看当前会话运行历史（1）" in expanders
    assert {"开发者数据（调试）· 调查计划与信息完整性", "开发者数据（调试）· 证据与工具执行结果",
            "开发者数据（调试）· 执行轨迹与指标"} <= set(expanders)

    priority_captions = [item.value for item in at.caption if "默认重点：" in item.value]
    assert len(priority_captions) == 1
    assert all(
        name in priority_captions[0]
        for name in ("failed_reader", "skipped_vector", "slow_success")
    )


def test_waiting_summary_and_old_state_degrade_safely(monkeypatch) -> None:
    waiting = _render(_state(waiting=True), monkeypatch)
    assert not waiting.exception
    visible = _visible(waiting)
    assert "等待补充｜缺少信息 1 项｜当前置信度 80%" in visible
    assert "待补充问题：请补充完整错误" in visible
    assert "完整错误信息" in visible

    old = _render({"session_id": "old", "messages": [], "trace_events": []}, monkeypatch)
    assert not old.exception
    assert [tab.label for tab in old.tabs] == ["诊断详情", "证据与工具", "运行观测"]
    old_visible = _visible(old)
    assert "未分类" in old_visible and "暂无调查计划" in old_visible
    assert "已采纳证据：0 条" in old_visible and "暂无执行路径" in old_visible
