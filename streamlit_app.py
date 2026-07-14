import os
import re
from datetime import datetime
from html import unescape
from pathlib import Path

import streamlit as st

from src.agent.service import resume_diagnosis, run_diagnosis
from src.storage.session_store import delete_session, list_sessions, load_session_state
from src.utils.history_manager import save_run_outputs
from src.evidence.validation import validate_answer_evidence
from src.observability.metrics import aggregate_run_metrics
from src.observability.trace import summarize
from src.core.version import APP_NAME, APP_VERSION


SESSION_STORE_PATH = os.getenv("AGENT_SESSION_STORE_PATH") or None
EXAMPLE_QUESTIONS = (
    ("排查项目启动失败", "我的项目启动失败了，帮我排查。"),
    ("处理模块缺失错误", "ModuleNotFoundError: No module named dotenv 应该怎么处理？"),
    ("解释 V2 工作流", "解释当前项目的 V2 工作流和证据流水线。"),
    ("定位会话恢复模块", "SQLite 会话恢复由哪些模块负责？"),
)


def _reset_current_session() -> None:
    st.session_state.current_session_id = None
    st.session_state.current_state = None
    st.session_state.analysis_running = False
    st.session_state.selected_session_id = None
    st.session_state.pending_delete_session_id = None
    st.session_state.pop("pending_example_question", None)
    st.session_state.pop("ui_notice", None)


def _load_session(session_id: str) -> None:
    state = load_session_state(session_id, db_path=SESSION_STORE_PATH)
    st.session_state.current_session_id = state["session_id"]
    st.session_state.current_state = state
    st.session_state.analysis_running = False
    st.session_state.selected_session_id = state["session_id"]
    st.session_state.pending_delete_session_id = None


def _queue_example_question(question: str) -> None:
    st.session_state.pending_example_question = question


def _session_label(row: dict) -> str:
    title = _safe_text(row.get("first_question") or "未命名会话", max_length=16)
    updated = str(row.get("updated_at", ""))
    try:
        updated_at = datetime.fromisoformat(updated.replace("Z", "+00:00"))
        local_updated = updated_at.astimezone() if updated_at.tzinfo else updated_at
        local_now = datetime.now().astimezone()
        timestamp = local_updated.strftime("%H:%M") if local_updated.date() == local_now.date() else local_updated.strftime("%m-%d %H:%M")
    except (TypeError, ValueError):
        timestamp = "--:--"
    return f"{title} · 第{row.get('turn_index', 0)}轮 · {timestamp}"


def _first_user_question(state: object) -> str:
    if not isinstance(state, dict):
        return "未命名会话"
    messages = state.get("messages", [])
    if isinstance(messages, list):
        for message in messages:
            if isinstance(message, dict) and message.get("role") == "user" and message.get("content"):
                return _safe_text(message["content"], max_length=22)
    return _safe_text(state.get("current_user_input") or state.get("user_question") or "未命名会话", max_length=22)


def _session_rows_with_titles(rows: list[dict]) -> list[dict]:
    titled = []
    for row in rows:
        item = dict(row)
        try:
            item["first_question"] = _first_user_question(
                load_session_state(str(item.get("session_id", "")), db_path=SESSION_STORE_PATH)
            )
        except Exception:
            item["first_question"] = "未命名会话"
        titled.append(item)
    return titled


def _save_legacy_outputs(result: dict) -> None:
    """Keep the existing JSONL/report outputs; SQLite deletion never calls this layer."""
    try:
        save_run_outputs(result)
    except Exception as exc:
        st.warning(f"历史记录或 Markdown 报告保存失败，但诊断会话已保存：{_safe_text(exc, max_length=160)}")


def _markdown_preview(content: object, *, max_chars: int = 1200) -> tuple[str, bool]:
    text = str(content or "")
    if len(text) <= max_chars:
        return text, False
    preview = text[:max_chars]
    if "\n" in preview:
        preview = preview.rsplit("\n", 1)[0]
    if preview.count("```") % 2:
        preview += "\n```"
    return preview.rstrip() + "\n\n> 报告较长，完整内容已折叠。", True


def _list_summary(value: object, *, empty: str) -> str:
    if not isinstance(value, list) or not value:
        return empty
    return "；".join(_safe_text(item, max_length=100) for item in value[-3:])


def _next_step_summary(report: str) -> str:
    match = re.search(r"(?ms)^##\s+(?:下一步建议|建议排查步骤).*?\n(.*?)(?=^##\s+|\Z)", report)
    if match:
        return _safe_text(match.group(1), max_length=260)
    return "继续按本轮完整报告中的建议核验，并反馈执行结果。"


def _render_incremental_answer(state: dict, message: dict, latest_user_input: str) -> None:
    report = str(message.get("content", ""))
    st.markdown("### 本轮诊断更新")
    st.markdown(
        f"- **新增信息**：{_safe_text(latest_user_input or '未记录本轮输入', max_length=180)}\n"
        f"- **新确认事实**：{_list_summary(state.get('confirmed_facts'), empty='本轮暂无新增已确认事实')}\n"
        f"- **已排除原因**：{_list_summary(state.get('eliminated_causes'), empty='本轮暂无新增排除项')}\n"
        f"- **判断变化**：{_safe_text(state.get('analysis') or '已结合本轮补充更新判断，详见完整报告。', max_length=220)}\n"
        f"- **下一步建议**：{_next_step_summary(report)}"
    )
    with st.expander("查看本轮完整报告", expanded=False):
        st.markdown(report or "暂无完整报告")


def _render_chat_history(state: dict) -> None:
    messages = state.get("messages", [])
    if not isinstance(messages, list):
        messages = []
    assistant_turn = 0
    latest_user_input = ""
    last_assistant_index = max(
        (index for index, item in enumerate(messages)
         if isinstance(item, dict) and item.get("role") == "assistant"),
        default=-1,
    )
    for index, raw in enumerate(messages):
        message = raw if isinstance(raw, dict) else {}
        role = message.get("role", "assistant")
        if role not in {"user", "assistant"}:
            continue
        if role == "user":
            latest_user_input = str(message.get("content", ""))
            with st.chat_message("user"):
                st.markdown(latest_user_input)
            continue
        assistant_turn += 1
        # The active clarification is rendered once in the dedicated prompt panel below.
        if state.get("awaiting_user_input") and index == last_assistant_index:
            continue
        with st.chat_message("assistant"):
            if assistant_turn == 1:
                report = str(message.get("content", ""))
                preview, truncated = _markdown_preview(report)
                st.markdown(preview)
                if truncated:
                    with st.expander("查看本轮完整报告", expanded=False):
                        st.markdown(report)
            else:
                _render_incremental_answer(state, message, latest_user_input)


def _render_clarification(state: dict) -> None:
    if not state.get("awaiting_user_input"):
        return
    missing = state.get("missing_information", [])
    if not isinstance(missing, list):
        missing = []
    with st.container(border=True):
        st.warning("需要补充信息")
        if missing:
            st.markdown("\n".join(f"- {_safe_text(item, max_length=140)}" for item in missing))
        pending = state.get("pending_question") or state.get("clarification_question")
        if pending and not missing:
            st.markdown(_safe_text(pending, max_length=300))
        st.caption("请在下方输入框补充以上信息。")


_SECRET_KEY = re.compile(r"(?:api[_-]?key|token|password|secret|authorization)", re.I)
_SECRET_VALUE = re.compile(
    r"(?i)(api[_-]?key|token|password|secret|authorization)(\s*[:=]\s*)([^\s,;]+)"
)
_WINDOWS_PATH = re.compile(r"(?i)\b[a-z]:\\(?:[^\s\\/:*?\"<>|]+\\)+")


def _safe_text(value: object, *, max_length: int = 240) -> str:
    text = str(value or "")
    text = _SECRET_VALUE.sub(r"\1\2[REDACTED]", text)
    text = _WINDOWS_PATH.sub(lambda _: "[LOCAL_PATH]\\", text)
    try:
        project = str(Path.cwd().resolve())
        text = text.replace(project, "[PROJECT_ROOT]").replace(project.replace("\\", "/"), "[PROJECT_ROOT]")
    except Exception:
        pass
    return summarize(text, max_length=max_length)


_MARKDOWN_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_HTML_TAG = re.compile(r"<[^>]+>")
_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")


def _plain_text_summary(value: object, *, max_length: int = 320) -> str:
    """Return a redacted, non-Markdown summary for compact evidence cards."""
    lines: list[str] = []
    for raw_line in str(value or "").splitlines():
        stripped = raw_line.strip()
        if re.match(r"^(?:```|~~~)", stripped) or _TABLE_SEPARATOR.match(stripped):
            continue
        if stripped.lower() in {"mermaid", "markdown", "html"}:
            continue
        text = unescape(_HTML_TAG.sub(" ", raw_line))
        text = _MARKDOWN_LINK.sub(r"\1", text)
        text = re.sub(r"^\s*(?:#{1,6}|>+)\s*", "", text)
        text = re.sub(r"^\s*(?:[-+*]|\d+[.)])\s+", "", text)
        text = text.replace("|", " ")
        text = re.sub(r"[*_~`]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            lines.append(text)
    return _safe_text(" ".join(lines) or "暂无内容", max_length=max_length)


def _safe_display(value: object, *, max_text: int = 2000, parent_key: str = "") -> object:
    if isinstance(value, dict):
        result = {}
        source = str(value.get("source", "")).lower()
        for key, item in value.items():
            if _SECRET_KEY.search(str(key)):
                result[key] = "[REDACTED]"
            elif key == "error" and item and not isinstance(item, dict):
                result[key] = "[REDACTED ERROR]"
            elif key == "content" and source.endswith((".env", "/.env")):
                result[key] = "[REDACTED .env content]"
            else:
                result[key] = _safe_display(item, max_text=max_text, parent_key=str(key))
        return result
    if isinstance(value, list):
        return [_safe_display(item, max_text=max_text, parent_key=parent_key) for item in value]
    if isinstance(value, tuple):
        return tuple(_safe_display(item, max_text=max_text, parent_key=parent_key) for item in value)
    if isinstance(value, str):
        return _safe_text(value, max_length=max_text)
    return value


def _status_label(status: object) -> str:
    normalized = str(status or "unknown").lower()
    return {
        "success": "✅ 成功", "done": "✅ 已完成", "accepted": "✅ 已采纳",
        "empty": "ℹ️ 无结果", "pending": "⏳ 待执行", "running": "🔄 执行中",
        "skipped": "⏭️ 已跳过", "failed": "⚠️ 失败", "rejected": "已拒绝",
        "unknown": "状态未知",
    }.get(normalized, f"状态：{_safe_text(normalized, max_length=30)}")


def _plan_target(item: dict) -> str:
    parameters = item.get("parameters", {}) if isinstance(item.get("parameters"), dict) else {}
    candidates = (
        item.get("target_file"), item.get("target_files"), parameters.get("file_path"),
        parameters.get("file_paths"), parameters.get("path"), parameters.get("paths"),
        parameters.get("directory"), parameters.get("root"),
    )
    for candidate in candidates:
        if isinstance(candidate, (list, tuple)) and candidate:
            return _safe_text("、".join(str(value) for value in candidate), max_length=180)
        if candidate:
            return _safe_text(candidate, max_length=180)
    return "未指定"


def _render_plan_summary(plan: object) -> None:
    items = plan if isinstance(plan, list) else []
    if not items:
        st.info("暂无调查计划")
        return
    for index, raw in enumerate(items, 1):
        item = raw if isinstance(raw, dict) else {}
        step_id = _safe_text(item.get("step_id") or item.get("step") or f"step_{index}", max_length=60)
        objective = _safe_text(item.get("objective") or "未提供目标", max_length=140)
        parameters = item.get("parameters", {}) if isinstance(item.get("parameters"), dict) else {}
        result = {
            key: value for key, value in item.items()
            if key not in {"step_id", "step", "objective", "tool_name", "status", "parameters", "target_file", "target_files"}
        }
        with st.container(border=True):
            st.markdown(f"**步骤：{step_id}**")
            st.caption(f"目标：{objective}")
            st.caption(
                f"工具：{_safe_text(item.get('tool_name') or 'unknown', max_length=80)} ｜ "
                f"目标文件：{_plan_target(item)} ｜ 状态：{_status_label(item.get('status'))}"
            )
            with st.expander(f"查看步骤详情 · {step_id}", expanded=False):
                st.caption("仅用于查看参数字典与完整执行结果。")
                st.json(_safe_display({"parameters": parameters, "result": result}))


def _render_evidence_group(title: str, items: list[dict]) -> None:
    st.markdown(f"**{title} · {len(items)} 条**")
    if not items:
        st.caption(f"暂无{title}")
    for index, item in enumerate(items, 1):
        metadata = item.get("metadata", {}) if isinstance(item.get("metadata"), dict) else {}
        citation = _safe_text(item.get("citation_id") or f"未编号-{index}", max_length=40)
        status = item.get("status", "unreviewed")
        with st.container(border=True):
            st.markdown(f"**{citation} · {_status_label(status)}**")
            st.caption(
                f"来源：{_safe_text(item.get('source') or 'unknown', max_length=140)} ｜ "
                f"定位：{_safe_text(item.get('locator') or '无', max_length=80)}"
            )
            st.text(_plain_text_summary(item.get("content"), max_length=320))
            relevance = item.get("relevance")
            rank_score = item.get("rank_score", metadata.get("rank_score"))
            with st.expander(f"更多信息 · {citation}", expanded=False):
                st.caption("相关度、排序分和 metadata 仅用于调试与排序核验。")
                st.json(_safe_display({
                    "source_type": item.get("source_type"),
                    "relevance": relevance,
                    "rank_score": rank_score,
                    "metadata": metadata,
                }))


def _tool_error_or_skip(item: dict) -> str:
    error = item.get("error") if isinstance(item.get("error"), dict) else {}
    if error:
        return f"错误类型：{_safe_text(error.get('error_type') or 'unknown', max_length=80)}"
    if str(item.get("status", "")).lower() == "skipped":
        content = str(item.get("content", ""))
        reason = content.split("skipped:", 1)[-1].strip() if "skipped:" in content else content
        return f"跳过原因：{_safe_text(reason or '未提供', max_length=120)}"
    return ""


def _render_tool_summary(results: object) -> None:
    items = results if isinstance(results, list) else []
    if not items:
        st.info("暂无工具执行记录")
        return
    for index, raw in enumerate(items, 1):
        item = raw if isinstance(raw, dict) else {}
        status = item.get("status", "unknown")
        with st.container(border=True):
            st.markdown(f"**{index}. {_safe_text(item.get('tool_name') or 'unknown', max_length=100)} · "
                        f"{_status_label(status)}**")
            try:
                duration = f"{float(item.get('duration_ms', 0) or 0):.3f} ms"
            except (TypeError, ValueError):
                duration = "N/A"
            sources = item.get("matched_sources", [])
            source_count = len(sources) if isinstance(sources, list) else 0
            st.caption(f"耗时：{duration} ｜ 匹配来源：{source_count}")
            safe_parameters = _safe_display(item.get("parameters", {}), max_text=160)
            st.write(f"参数：{_safe_text(safe_parameters, max_length=220)}")
            detail = _tool_error_or_skip(item)
            if detail:
                st.caption(detail)


def _render_information_summary(state: dict) -> None:
    st.write(f"needs_clarification：{'是' if state.get('needs_clarification', False) else '否'}")
    missing = state.get("missing_information", [])
    if isinstance(missing, list) and missing:
        st.write("missing_information：" + "；".join(_safe_text(item, max_length=120) for item in missing))
    else:
        st.write("missing_information：无")
    st.write(f"pending_question：{_safe_text(state.get('pending_question') or '无', max_length=240)}")
    st.write(f"awaiting_user_input：{'是' if state.get('awaiting_user_input', False) else '否'}")


def _render_v2_details(state: dict) -> None:
    plan = state.get("investigation_plan", [])
    raw_evidence = state.get("evidence", [])
    evidence = raw_evidence if isinstance(raw_evidence, list) else []
    tools = state.get("tool_results", [])
    evidence_items = [item for item in evidence if isinstance(item, dict)] if isinstance(evidence, list) else []
    accepted = [item for item in evidence_items if item.get("status") == "accepted"]
    rejected = [item for item in evidence_items if item.get("status") == "rejected"]
    other = [item for item in evidence_items if item.get("status") not in {"accepted", "rejected"}]
    with st.expander("V2 调查计划", expanded=False):
        _render_plan_summary(plan)
    with st.expander("开发者数据（调试）· V2 调查计划", expanded=False):
        st.caption("仅用于调试，展示经过脱敏处理的原始结构化数据。")
        st.json(_safe_display(plan))
    with st.expander("V2 结构化证据", expanded=False):
        _render_evidence_group("Accepted Evidence", accepted)
        _render_evidence_group("Rejected Evidence", rejected)
        if other:
            _render_evidence_group("Unreviewed Evidence", other)
    with st.expander("开发者数据（调试）· V2 结构化证据", expanded=False):
        st.caption("仅用于调试，展示经过脱敏处理的原始结构化数据。")
        st.json(_safe_display(evidence))
    with st.expander("V2 工具执行状态", expanded=False):
        _render_tool_summary(tools)
    with st.expander("开发者数据（调试）· V2 工具执行结果", expanded=False):
        st.caption("仅用于调试，展示经过脱敏处理的原始结构化数据。")
        st.json(_safe_display(tools))
    with st.expander("V2 信息完整性", expanded=False):
        _render_information_summary(state)
    with st.expander("开发者数据（调试）· V2 信息完整性", expanded=False):
        st.caption("仅用于调试，展示经过脱敏处理的原始结构化数据。")
        st.json(_safe_display({
            "needs_clarification": state.get("needs_clarification", False),
            "clarification_question": state.get("clarification_question", ""),
            "missing_information": state.get("missing_information", []),
            "pending_question": state.get("pending_question", ""),
            "awaiting_user_input": state.get("awaiting_user_input", False),
        }))


def _observability_values(state: dict) -> dict:
    """Build a display-only, content-safe view that also supports pre-V2.3 State."""
    metrics = state.get("run_metrics")
    if not isinstance(metrics, dict) or "event_count" not in metrics:
        candidate = aggregate_run_metrics(state.get("trace_events", []))
        metrics = candidate if isinstance(candidate, dict) and "event_count" in candidate else {}
    raw_evidence = state.get("evidence", [])
    evidence = raw_evidence if isinstance(raw_evidence, list) else []
    accepted = sum(item.get("status") == "accepted" for item in evidence if isinstance(item, dict))
    rejected = sum(item.get("status") == "rejected" for item in evidence if isinstance(item, dict))
    try:
        validation = validate_answer_evidence(
            final_answer=state.get("final_answer", ""), evidence=evidence,
            top_k=state.get("evidence_top_k"), explicit_file_entities=state.get("key_entities", []),
        )["valid"]
    except Exception:
        validation = False
    return {"run_metrics": metrics, "session_metrics": state.get("session_metrics", {}),
            "trace_events": state.get("trace_events", []), "accepted": accepted, "rejected": rejected,
            "citation_valid": validation}


def _render_observability(state: dict) -> None:
    view = _observability_values(state); metrics = view["run_metrics"]
    with st.expander("运行观测", expanded=False):
        st.markdown("#### 当前 Run")
        columns = st.columns(4)
        values = [
            ("总耗时 (ms)", f"{float(metrics.get('total_duration_ms', 0) or 0):.3f}"),
            ("节点数", metrics.get("node_count", 0)), ("工具调用", metrics.get("tool_call_count", 0)),
            ("LLM 调用", metrics.get("llm_call_count", 0)),
            ("工具成功/空", f"{metrics.get('tool_success_count', 0)} / {metrics.get('tool_empty_count', 0)}"),
            ("工具失败/跳过", f"{metrics.get('tool_failed_count', 0)} / {metrics.get('tool_skipped_count', 0)}"),
            ("LLM 失败", metrics.get("llm_failed_count", 0)),
            ("Fallback", "是" if metrics.get("fallback_used") else "否"),
            ("错误数", metrics.get("error_count", 0)), ("重试数", metrics.get("retry_count", 0)),
            ("Evidence 接纳/拒绝", f"{view['accepted']} / {view['rejected']}"),
            ("引用验证", "通过" if view["citation_valid"] else "未通过"),
        ]
        for index, (label, value) in enumerate(values): columns[index % 4].metric(label, value)
        for label, event in (("最慢事件", metrics.get("slowest_event")), ("最慢工具", metrics.get("slowest_tool"))):
            if event:
                st.caption(f"{label}：{summarize(event.get('event_type', ''), max_length=40)} / "
                           f"{summarize(event.get('name', ''), max_length=100)} / {float(event.get('duration_ms', 0) or 0):.3f} ms")

        session = view["session_metrics"] if isinstance(view["session_metrics"], dict) else {}
        totals = session.get("totals", {}) if isinstance(session.get("totals"), dict) else {}
        runs = session.get("runs", {}) if isinstance(session.get("runs"), dict) else {}
        st.markdown("#### 当前 Session 累计")
        st.write(f"运行数：{session.get('run_count', len(runs))} ｜ 总轮次：{state.get('turn_index', 0)} ｜ "
                 f"累计耗时：{float(totals.get('total_duration_ms', 0) or 0):.3f} ms ｜ "
                 f"累计工具调用：{totals.get('tool_call_count', 0)} ｜ 累计 LLM 调用：{totals.get('llm_call_count', 0)} ｜ "
                 f"Fallback 次数：{sum(bool(item.get('fallback_used')) for item in runs.values() if isinstance(item, dict))} ｜ "
                 f"错误数：{totals.get('error_count', 0)}")
        if runs:
            st.markdown("**最近各轮摘要**")
            for run_id, item in list(runs.items())[-5:]:
                st.caption(f"{summarize(run_id, max_length=16)}：{float(item.get('total_duration_ms', 0) or 0):.3f} ms，"
                           f"工具 {item.get('tool_call_count', 0)}，LLM {item.get('llm_call_count', 0)}，错误 {item.get('error_count', 0)}")

        events = view["trace_events"] if isinstance(view["trace_events"], list) else []
        nodes = [summarize(item.get("name", "unknown"), max_length=80) for item in events
                 if isinstance(item, dict) and item.get("event_type") == "node"]
        st.markdown("#### 诊断执行路径")
        st.code(" → ".join(nodes) if nodes else "暂无节点路径")
        st.markdown("#### Trace 明细")
        if not events:
            st.info("暂无运行事件")
        for index, event in enumerate(events, 1):
            if not isinstance(event, dict): continue
            event_type = summarize(event.get("event_type", "unknown"), max_length=40)
            name = summarize(event.get("name", "unknown"), max_length=100)
            status = summarize(event.get("status", "unknown"), max_length=20)
            duration = float(event.get("duration_ms", 0) or 0)
            title = f"{index}. {event_type} · {name} · {status} · {duration:.3f} ms"
            if status == "failed": st.error(f"失败事件：{event_type} / {name}")
            with st.popover(title):
                st.json({"event_type": event_type, "name": name, "status": status,
                         "duration_ms": duration,
                         "input_summary": summarize(event.get("input_summary", ""), max_length=300),
                         "output_summary": summarize(event.get("output_summary", ""), max_length=300),
                         "error": "[REDACTED ERROR]" if event.get("error") else None})


def _state_list(state: dict, key: str) -> list:
    value = state.get(key, [])
    return value if isinstance(value, list) else []


def _render_fact_list(title: str, values: object) -> None:
    st.markdown(f"#### {title}")
    items = values if isinstance(values, list) else []
    if items:
        st.markdown("\n".join(f"- {_safe_text(item, max_length=180)}" for item in items))
    else:
        st.caption("暂无")


def _render_diagnostic_tab(state: dict) -> None:
    columns = st.columns(3)
    task_type = state.get("fault_category") or state.get("task_type") or "未分类"
    try:
        confidence = f"{float(state.get('confidence', 0) or 0):.0%}"
    except (TypeError, ValueError):
        confidence = "N/A"
    columns[0].metric("当前任务类型", _safe_text(task_type, max_length=80))
    columns[1].metric("当前置信度", confidence)
    columns[2].metric("风险等级", _safe_text(state.get("risk_level") or "unknown", max_length=30))

    needs = bool(state.get("needs_clarification") or state.get("awaiting_user_input"))
    st.markdown(f"#### 信息完整性：{'等待补充' if needs else '可继续诊断'}")
    pending = state.get("pending_question") or state.get("clarification_question")
    if needs and pending:
        st.warning(f"待补充问题：{_safe_text(pending, max_length=300)}")
    missing = _state_list(state, "missing_information")
    if missing:
        st.markdown("**缺少信息**\n" + "\n".join(
            f"- {_safe_text(item, max_length=160)}" for item in missing
        ))
    else:
        st.caption("缺少信息：无")

    st.markdown("#### 调查计划")
    _render_plan_summary(state.get("investigation_plan", []))
    _render_fact_list("已确认事实", state.get("confirmed_facts"))
    _render_fact_list("已排除原因", state.get("eliminated_causes"))
    _render_fact_list("用户操作", state.get("user_actions"))

    with st.expander("开发者数据（调试）· 调查计划与信息完整性", expanded=False):
        st.caption("仅用于调试，展示经过脱敏处理的原始计划与信息完整性数据。")
        st.json(_safe_display({
            "investigation_plan": state.get("investigation_plan", []),
            "needs_clarification": state.get("needs_clarification", False),
            "missing_information": state.get("missing_information", []),
            "pending_question": state.get("pending_question", ""),
            "awaiting_user_input": state.get("awaiting_user_input", False),
            "confirmed_facts": state.get("confirmed_facts", []),
            "eliminated_causes": state.get("eliminated_causes", []),
            "user_actions": state.get("user_actions", []),
        }))


def _rejection_reason_counts(items: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        metadata = item.get("metadata", {}) if isinstance(item.get("metadata"), dict) else {}
        reasons = metadata.get("rejection_reasons", [])
        if not isinstance(reasons, list):
            reasons = [reasons] if reasons else []
        for reason in reasons:
            label = _safe_text(reason, max_length=80)
            counts[label] = counts.get(label, 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: (-pair[1], pair[0])))


def _tool_duration(item: dict) -> float:
    try:
        return max(0.0, float(item.get("duration_ms", 0) or 0))
    except (TypeError, ValueError):
        return 0.0


def _priority_tools(items: list[dict]) -> list[dict]:
    indexes = [index for index, item in enumerate(items) if item.get("status") in {"failed", "skipped"}]
    if items:
        slowest = max(range(len(items)), key=lambda index: _tool_duration(items[index]))
        if slowest not in indexes:
            indexes.append(slowest)
    return [items[index] for index in indexes]


def _render_evidence_tool_tab(state: dict) -> None:
    evidence = [item for item in _state_list(state, "evidence") if isinstance(item, dict)]
    accepted = [item for item in evidence if item.get("status") == "accepted"]
    rejected = [item for item in evidence if item.get("status") == "rejected"]
    if not evidence:
        st.info("暂无证据。完成调查后，证据摘要会显示在这里。")
    st.markdown(f"**已采纳证据：{len(accepted)} 条**")
    _render_evidence_group("默认展示前 6 条", accepted[:6])
    if len(accepted) > 6:
        with st.expander(f"显示全部已采纳证据（{len(accepted)}）", expanded=False):
            _render_evidence_group("全部已采纳证据", accepted)

    reason_counts = _rejection_reason_counts(rejected)
    st.markdown(f"**已拒绝证据：{len(rejected)} 条**")
    if reason_counts:
        st.caption("主要拒绝原因：" + " ｜ ".join(
            f"{reason} × {count}" for reason, count in list(reason_counts.items())[:5]
        ))
    else:
        st.caption("主要拒绝原因：无")
    if rejected:
        with st.expander(f"查看已拒绝证据（{len(rejected)}）", expanded=False):
            _render_evidence_group("已拒绝证据", rejected)

    tools = [item for item in _state_list(state, "tool_results") if isinstance(item, dict)]
    status_counts = {status: sum(item.get("status") == status for item in tools)
                     for status in ("success", "empty", "skipped", "failed")}
    st.markdown("#### 工具执行结果")
    status_names = {"success": "成功", "empty": "无结果", "skipped": "已跳过", "failed": "失败"}
    st.write(" ｜ ".join(f"{status_names[status]}：{count}" for status, count in status_counts.items()))
    st.markdown("**重点工具调用 · 失败 / 跳过 / 最慢**")
    priority = _priority_tools(tools)
    if priority:
        st.caption(
            "默认重点："
            + " ｜ ".join(
                _safe_text(item.get("tool_name") or "unknown_tool", max_length=80)
                for item in priority
            )
        )
        _render_tool_summary(priority)
    else:
        _render_tool_summary(priority)
    if tools:
        with st.expander(f"查看全部工具调用（{len(tools)}）", expanded=False):
            _render_tool_summary(tools)

    with st.expander("开发者数据（调试）· 证据与工具执行结果", expanded=False):
        st.caption("仅用于调试，展示经过脱敏处理的完整证据与工具执行数据。")
        st.json(_safe_display({"evidence": evidence, "tool_results": tools}))


def _render_trace_event(event: dict, index: int) -> None:
    event_type = _safe_text(event.get("event_type", "unknown"), max_length=40)
    name = _safe_text(event.get("name", "unknown"), max_length=100)
    status = _safe_text(event.get("status", "unknown"), max_length=20)
    try:
        duration = float(event.get("duration_ms", 0) or 0)
    except (TypeError, ValueError):
        duration = 0.0
    with st.container(border=True):
        st.markdown(f"**{index}. {event_type} · {name} · {status} · {duration:.3f} ms**")
        st.caption(f"输入：{_safe_text(event.get('input_summary', ''), max_length=200)}")
        st.caption(f"输出：{_safe_text(event.get('output_summary', ''), max_length=200)}")
        if event.get("error"):
            st.caption("⚠️ 该事件记录了错误；详细内容已脱敏。")


def _render_observability_tab(state: dict) -> None:
    view = _observability_values(state)
    metrics = view["run_metrics"] if isinstance(view["run_metrics"], dict) else {}
    events = view["trace_events"] if isinstance(view["trace_events"], list) else []
    if state.get("run_metrics") or events:
        values = [
            ("总耗时 (ms)", f"{float(metrics.get('total_duration_ms', 0) or 0):.3f}"),
            ("节点数", metrics.get("node_count", 0)),
            ("工具调用", metrics.get("tool_call_count", 0)),
            ("LLM 调用", metrics.get("llm_call_count", 0)),
            ("降级回答", "是" if metrics.get("fallback_used") else "否"),
            ("错误数", metrics.get("error_count", 0)),
            ("引用验证", "通过" if view["citation_valid"] else "未通过"),
        ]
        columns = st.columns(4)
        for index, (label, value) in enumerate(values):
            columns[index % 4].metric(label, value)
    else:
        st.info("暂无本次运行指标。完成一次诊断后会显示耗时和调用统计。")

    session = view["session_metrics"] if isinstance(view["session_metrics"], dict) else {}
    totals = session.get("totals", {}) if isinstance(session.get("totals"), dict) else {}
    runs = session.get("runs", {}) if isinstance(session.get("runs"), dict) else {}
    st.markdown("**当前会话运行汇总**")
    if session or runs:
        st.write(f"运行次数：{session.get('run_count', len(runs))} ｜ "
                 f"累计耗时：{float(totals.get('total_duration_ms', 0) or 0):.3f} ms")
    else:
        st.caption("暂无当前会话运行历史")

    nodes = [_safe_text(item.get("name", "unknown"), max_length=80) for item in events
             if isinstance(item, dict) and item.get("event_type") == "node"]
    st.markdown("**简化执行路径**")
    st.code(" → ".join(nodes) if nodes else "暂无执行路径")

    with st.expander(f"查看执行轨迹明细（{len(events)}）", expanded=False):
        if not events:
            st.info("暂无执行轨迹。完成一次诊断后会显示节点和工具事件。")
        for index, event in enumerate(events, 1):
            if isinstance(event, dict):
                _render_trace_event(event, index)

    with st.expander(f"查看当前会话运行历史（{len(runs)}）", expanded=False):
        if not runs:
            st.info("暂无当前会话运行历史")
        for run_id, item in list(runs.items())[-10:]:
            if not isinstance(item, dict):
                continue
            st.caption(f"{_safe_text(run_id, max_length=16)}："
                       f"{float(item.get('total_duration_ms', 0) or 0):.3f} ms，"
                       f"工具 {item.get('tool_call_count', 0)}，LLM {item.get('llm_call_count', 0)}，"
                       f"错误 {item.get('error_count', 0)}")

    with st.expander("开发者数据（调试）· 执行轨迹与指标", expanded=False):
        st.caption("仅用于调试，展示经过脱敏处理的执行轨迹与运行指标。")
        st.json(_safe_display({
            "run_metrics": metrics, "session_metrics": session, "trace_events": events,
        }))


def _render_diagnostic_summary(state: dict) -> None:
    view = _observability_values(state)
    if state.get("needs_clarification") or state.get("awaiting_user_input"):
        try:
            confidence = f"{float(state.get('confidence', 0) or 0):.0%}"
        except (TypeError, ValueError):
            confidence = "N/A"
        missing_count = len(_state_list(state, "missing_information"))
        st.info(f"等待补充｜缺少信息 {missing_count} 项｜当前置信度 {confidence}")
        return
    metrics = view["run_metrics"] if isinstance(view["run_metrics"], dict) else {}
    evidence_count = len(_state_list(state, "evidence"))
    tool_count = len(_state_list(state, "tool_results"))
    duration_seconds = float(metrics.get("total_duration_ms", 0) or 0) / 1000
    task = _safe_text(state.get("fault_category") or state.get("task_type") or "未分类", max_length=60)
    if metrics.get("error_count"):
        status = "已完成（含异常）"
    elif metrics.get("fallback_used"):
        status = "已完成（已降级）"
    else:
        status = "已完成"
    st.info(f"任务类型：{task}｜当前状态：{status}｜证据 {evidence_count} 条｜"
            f"工具 {tool_count} 次｜耗时 {duration_seconds:.2f} 秒｜"
            f"引用验证：{'通过' if view['citation_valid'] else '未通过'}")


def _render_diagnostic_workspace(state: dict) -> None:
    _render_diagnostic_summary(state)
    diagnostic_tab, evidence_tab, observability_tab = st.tabs(["诊断详情", "证据与工具", "运行观测"])
    with diagnostic_tab:
        _render_diagnostic_tab(state)
    with evidence_tab:
        _render_evidence_tool_tab(state)
    with observability_tab:
        _render_observability_tab(state)


st.set_page_config(page_title=f"{APP_NAME} v{APP_VERSION}", layout="wide")
st.session_state.setdefault("current_session_id", None)
st.session_state.setdefault("current_state", None)
st.session_state.setdefault("analysis_running", False)
st.session_state.setdefault("selected_session_id", None)
st.session_state.setdefault("pending_delete_session_id", None)
# A previous script interruption or browser refresh must not preserve a stale UI-only running flag.
if st.session_state.analysis_running:
    st.session_state.analysis_running = False

with st.sidebar:
    st.header("会话管理")
    if st.button("新建会话", use_container_width=True):
        _reset_current_session()
        st.rerun()

    try:
        sessions = _session_rows_with_titles(list_sessions(limit=20, db_path=SESSION_STORE_PATH))
    except Exception as exc:
        sessions = []
        st.warning(f"暂时无法读取历史会话。详情：{_safe_text(exc, max_length=160)}")

    st.subheader("最近会话")
    selected_id = None
    if sessions:
        session_ids = [row["session_id"] for row in sessions]
        active_session_id = st.session_state.current_session_id
        selected_id = st.selectbox(
            "选择历史会话",
            session_ids,
            index=None,
            placeholder="请选择会话",
            format_func=lambda value, active_id=active_session_id: (
                ("✓ " if value == active_id else "")
                + _session_label(next(row for row in sessions if row["session_id"] == value))
            ),
        )
        st.session_state.selected_session_id = selected_id
    else:
        st.session_state.selected_session_id = None
        st.info("暂无历史会话。提交第一条问题后会自动创建。")

    if st.button("恢复会话", disabled=selected_id is None, use_container_width=True):
        try:
            _load_session(selected_id)
            st.session_state.ui_notice = "会话已恢复"
            st.rerun()
        except Exception as exc:
            st.error(f"暂时无法恢复会话，请重试。详情：{_safe_text(exc, max_length=160)}")

    if st.button("删除会话", disabled=selected_id is None, use_container_width=True):
        st.session_state.pending_delete_session_id = selected_id

    pending_delete = st.session_state.pending_delete_session_id
    if pending_delete and pending_delete == selected_id and pending_delete in [row.get("session_id") for row in sessions]:
        pending_row = next(row for row in sessions if row.get("session_id") == pending_delete)
        with st.container(border=True):
            st.warning(f"确认删除“{_safe_text(pending_row.get('first_question') or '该会话', max_length=24)}”？此操作不可撤销。")
            confirm_column, cancel_column = st.columns(2)
            if confirm_column.button("确认删除", use_container_width=True):
                try:
                    deleted = delete_session(pending_delete, db_path=SESSION_STORE_PATH)
                    if pending_delete == st.session_state.current_session_id:
                        _reset_current_session()
                    else:
                        st.session_state.selected_session_id = None
                        st.session_state.pending_delete_session_id = None
                    if deleted:
                        st.session_state.ui_notice = "会话已删除"
                        st.rerun()
                    else:
                        st.warning("该会话不存在或已经删除。")
                except Exception as exc:
                    st.error(f"暂时无法删除会话，请重试。详情：{_safe_text(exc, max_length=160)}")
            if cancel_column.button("取消", use_container_width=True):
                st.session_state.pending_delete_session_id = None
                st.rerun()
    elif pending_delete:
        st.session_state.pending_delete_session_id = None

    current = st.session_state.current_state or {}
    st.divider()
    current_title = _first_user_question(current) if current else "新会话"
    st.markdown("**当前会话**")
    st.caption(f"{current_title}｜第{current.get('turn_index', 0)}轮")
    if st.session_state.current_session_id:
        with st.expander("会话详情", expanded=False):
            st.caption(f"session_id：{st.session_state.current_session_id}")

st.title(f"{APP_NAME} v{APP_VERSION}")
st.caption("基于 LangGraph、RAG 和多轮证据链的工程排障助手")
notice = st.session_state.pop("ui_notice", None)
if notice:
    st.toast(_safe_text(notice, max_length=80), icon="✅")
state = st.session_state.current_state

if state:
    _render_chat_history(state)
    _render_clarification(state)
    _render_diagnostic_workspace(state)
else:
    st.info("描述故障现象、完整错误和运行环境，助手会生成可追溯的调查计划与诊断建议。")
    st.markdown("**从示例问题开始**")
    st.caption("点击示例后将直接提交；也可以在下方输入自己的问题。")
    example_columns = st.columns(2)
    for index, (label, question) in enumerate(EXAMPLE_QUESTIONS):
        example_columns[index % 2].button(
            label,
            key=f"example_question_{index}",
            help=question,
            on_click=_queue_example_question,
            args=(question,),
            use_container_width=True,
        )

typed_input = st.chat_input("输入问题或补充信息")
user_input = typed_input or st.session_state.pop("pending_example_question", None)
if user_input:
    st.session_state.analysis_running = True
    try:
        with st.spinner("正在运行诊断，请稍候……"):
            current_session_id = st.session_state.current_session_id
            if current_session_id:
                result = resume_diagnosis(
                    current_session_id,
                    user_input,
                    persist=True,
                    session_store_path=SESSION_STORE_PATH,
                )
            else:
                result = run_diagnosis(
                    user_input,
                    persist=True,
                    session_store_path=SESSION_STORE_PATH,
                )
        _save_legacy_outputs(result)
        st.session_state.current_session_id = result["session_id"]
        st.session_state.current_state = result
        st.session_state.selected_session_id = result["session_id"]
        st.session_state.pending_delete_session_id = None
        st.session_state.ui_notice = "诊断已完成"
        st.session_state.analysis_running = False
        st.rerun()
    except Exception as exc:
        st.error(f"诊断未完成，请检查输入后重试。详情：{_safe_text(exc, max_length=180)}")
    finally:
        st.session_state.analysis_running = False
