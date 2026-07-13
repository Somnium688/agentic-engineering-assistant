import os

import streamlit as st

from src.agent.service import resume_diagnosis, run_diagnosis
from src.storage.session_store import delete_session, list_sessions, load_session_state
from src.utils.history_manager import save_run_outputs


SESSION_STORE_PATH = os.getenv("AGENT_SESSION_STORE_PATH") or None


def _reset_current_session() -> None:
    st.session_state.current_session_id = None
    st.session_state.current_state = None


def _load_session(session_id: str) -> None:
    state = load_session_state(session_id, db_path=SESSION_STORE_PATH)
    st.session_state.current_session_id = state["session_id"]
    st.session_state.current_state = state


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


def _render_v2_details(state: dict) -> None:
    with st.expander("V2 调查计划", expanded=False):
        st.json(state.get("investigation_plan", []))
    with st.expander("V2 结构化证据", expanded=False):
        st.json(state.get("evidence", []))
    with st.expander("V2 工具执行状态", expanded=False):
        st.json(state.get("tool_results", []))
    with st.expander("V2 信息完整性", expanded=False):
        st.json({
            "needs_clarification": state.get("needs_clarification", False),
            "clarification_question": state.get("clarification_question", ""),
            "missing_information": state.get("missing_information", []),
            "pending_question": state.get("pending_question", ""),
            "awaiting_user_input": state.get("awaiting_user_input", False),
        })


st.set_page_config(page_title="工程资料智能排障 Agent", layout="wide")
st.session_state.setdefault("current_session_id", None)
st.session_state.setdefault("current_state", None)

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

st.title("工程资料智能排障 Agent")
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
else:
    st.info("这是一个新会话。请在下方输入工程问题。")

user_input = st.chat_input("输入问题或补充信息")
if user_input:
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
        st.rerun()
    except Exception as exc:
        st.error(f"Agent 运行失败：{exc}")
