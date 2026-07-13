import os
import re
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


def _reset_current_session() -> None:
    st.session_state.current_session_id = None
    st.session_state.current_state = None
    st.session_state.analysis_running = False


def _load_session(session_id: str) -> None:
    state = load_session_state(session_id, db_path=SESSION_STORE_PATH)
    st.session_state.current_session_id = state["session_id"]
    st.session_state.current_state = state
    st.session_state.analysis_running = False


def _session_label(row: dict) -> str:
    session_id = row.get("session_id", "")
    updated = str(row.get("updated_at", ""))[:19].replace("T", " ")
    return f"{updated} · {session_id[:8]} · 第 {row.get('turn_index', 0)} 轮"


def _save_legacy_outputs(result: dict) -> None:
    """Keep the existing JSONL/report outputs; SQLite deletion never calls this layer."""
    try:
        save_run_outputs(result)
    except Exception as exc:
        st.warning(f"历史记录或 Markdown 报告保存失败，但诊断会话已保存：{exc}")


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


def _safe_display(value: object, *, max_text: int = 2000, parent_key: str = "") -> object:
    if isinstance(value, dict):
        result = {}
        source = str(value.get("source", "")).lower()
        for key, item in value.items():
            if _SECRET_KEY.search(str(key)):
                result[key] = "[REDACTED]"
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
        "success": "✅ success", "done": "✅ done", "accepted": "✅ accepted",
        "empty": "ℹ️ empty", "pending": "⏳ pending", "running": "🔄 running",
        "skipped": "⏭️ skipped", "failed": "❌ failed", "rejected": "❌ rejected",
    }.get(normalized, f"• {normalized}")


def _render_plan_summary(plan: object) -> None:
    items = plan if isinstance(plan, list) else []
    if not items:
        st.info("暂无调查计划")
        return
    for index, raw in enumerate(items, 1):
        item = raw if isinstance(raw, dict) else {}
        with st.container(border=True):
            st.markdown(f"**{_safe_text(item.get('step_id') or f'step_{index}', max_length=60)} · "
                        f"{_safe_text(item.get('objective') or '未提供目标', max_length=120)}**")
            st.caption(f"工具：{_safe_text(item.get('tool_name') or 'unknown', max_length=80)} ｜ "
                       f"状态：{_status_label(item.get('status'))}")
            summary = _safe_text(item.get("result_summary") or "暂无结果摘要", max_length=240)
            st.write(summary)


def _render_evidence_group(title: str, items: list[dict]) -> None:
    st.markdown(f"#### {title}（{len(items)}）")
    if not items:
        st.caption("暂无")
    for index, item in enumerate(items, 1):
        metadata = item.get("metadata", {}) if isinstance(item.get("metadata"), dict) else {}
        citation = _safe_text(item.get("citation_id") or f"未编号-{index}", max_length=40)
        status = item.get("status", "unreviewed")
        with st.container(border=True):
            st.markdown(f"**{citation} · {_status_label(status)}**")
            st.caption(
                f"类型：{_safe_text(item.get('source_type') or 'unknown', max_length=40)} ｜ "
                f"来源：{_safe_text(item.get('source') or 'unknown', max_length=140)} ｜ "
                f"定位：{_safe_text(item.get('locator') or '无', max_length=80)}"
            )
            st.write(_safe_text(item.get("content") or "暂无内容", max_length=360))
            relevance = item.get("relevance")
            rank_score = item.get("rank_score", metadata.get("rank_score"))
            st.caption(f"relevance：{relevance if relevance is not None else 'N/A'} ｜ "
                       f"rank_score：{rank_score if rank_score is not None else 'N/A'}")
            if str(status).lower() == "rejected":
                reasons = metadata.get("rejection_reasons", [])
                reason_text = "、".join(_safe_text(reason, max_length=100) for reason in reasons) if isinstance(reasons, list) else _safe_text(reasons)
                st.warning(f"拒绝原因：{reason_text or '未提供'}")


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
            st.caption(f"耗时：{duration} ｜ matched sources：{source_count}")
            safe_parameters = _safe_display(item.get("parameters", {}), max_text=160)
            st.write(f"参数：{_safe_text(safe_parameters, max_length=220)}")
            detail = _tool_error_or_skip(item)
            if detail:
                (st.error if str(status).lower() == "failed" else st.info)(detail)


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
    with st.expander("V2 调查计划 · 查看原始数据", expanded=False):
        st.json(_safe_display(plan))
    with st.expander("V2 结构化证据", expanded=False):
        _render_evidence_group("Accepted Evidence", accepted)
        _render_evidence_group("Rejected Evidence", rejected)
        if other:
            _render_evidence_group("Unreviewed Evidence", other)
    with st.expander("V2 结构化证据 · 查看原始数据", expanded=False):
        st.json(_safe_display(evidence))
    with st.expander("V2 工具执行状态", expanded=False):
        _render_tool_summary(tools)
    with st.expander("V2 工具执行状态 · 查看原始数据", expanded=False):
        st.json(_safe_display(tools))
    with st.expander("V2 信息完整性", expanded=False):
        _render_information_summary(state)
    with st.expander("V2 信息完整性 · 查看原始数据", expanded=False):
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


st.set_page_config(page_title=f"{APP_NAME} v{APP_VERSION}", layout="wide")
st.session_state.setdefault("current_session_id", None)
st.session_state.setdefault("current_state", None)
st.session_state.setdefault("analysis_running", False)
# A previous script interruption or browser refresh must not preserve a stale UI-only running flag.
if st.session_state.analysis_running:
    st.session_state.analysis_running = False

with st.sidebar:
    st.header("会话")
    if st.button("新建会话", use_container_width=True):
        _reset_current_session()
        st.rerun()

    try:
        sessions = list_sessions(limit=20, db_path=SESSION_STORE_PATH)
    except Exception as exc:
        sessions = []
        st.warning(f"读取 SQLite 会话列表失败：{exc}")

    st.subheader("最近会话")
    if sessions:
        session_ids = [row["session_id"] for row in sessions]
        selected_id = st.selectbox(
            "选择历史会话",
            session_ids,
            index=None,
            placeholder="请选择会话",
            format_func=lambda value: _session_label(next(row for row in sessions if row["session_id"] == value)),
        )
        if st.button("恢复会话", disabled=selected_id is None, use_container_width=True):
            try:
                _load_session(selected_id)
                st.rerun()
            except Exception as exc:
                st.error(f"恢复会话失败：{exc}")
        if st.button("删除会话", disabled=selected_id is None, use_container_width=True):
            try:
                deleted = delete_session(selected_id, db_path=SESSION_STORE_PATH)
                if selected_id == st.session_state.current_session_id:
                    _reset_current_session()
                if deleted:
                    st.rerun()
                else:
                    st.warning("会话不存在或已删除。")
            except Exception as exc:
                st.error(f"删除会话失败：{exc}")
    else:
        st.info("暂无 SQLite 会话。提交第一条消息后会自动创建。")

    current = st.session_state.current_state or {}
    st.divider()
    st.caption(f"session_id：{st.session_state.current_session_id or '新会话'}")
    st.caption(f"turn_index：{current.get('turn_index', 0)}")

st.title(f"{APP_NAME} v{APP_VERSION}")
state = st.session_state.current_state

if state:
    for message in state.get("messages", []):
        role = message.get("role", "assistant")
        if role not in {"user", "assistant"}:
            continue
        with st.chat_message(role):
            st.markdown(message.get("content", ""))

    pending_question = state.get("pending_question", "")
    if pending_question:
        st.info(f"待补充：{pending_question}")
    if state.get("awaiting_user_input"):
        st.warning("当前诊断正在等待你的补充信息，请在下方继续回复。")
    _render_v2_details(state)
    _render_observability(state)
else:
    st.info("这是一个新会话。请在下方输入工程问题。")

user_input = st.chat_input("输入问题或补充信息")
if user_input:
    st.session_state.analysis_running = True
    try:
        with st.spinner("正在分析并保存会话……"):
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
        st.session_state.analysis_running = False
        st.rerun()
    except Exception as exc:
        st.error(f"Agent 运行失败：{exc}")
    finally:
        st.session_state.analysis_running = False
