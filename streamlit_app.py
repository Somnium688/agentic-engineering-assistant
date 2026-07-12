import streamlit as st
from pathlib import Path

from src.agent.service import run_diagnosis
from src.utils.history_manager import (
    clear_history,
    load_history_records,
    save_run_outputs,
)


EXAMPLES = [
    {
        "title": "代码结构解释",
        "question": "请帮我解释这个项目中 state.py、nodes.py、workflow.py、main.py 分别负责什么。",
    },
    {
        "title": "依赖安装问题",
        "question": "运行 python main.py 时报错 ModuleNotFoundError: No module named 'dotenv'，请帮我结合 requirements.txt 和知识库分析原因。",
    },
    {
        "title": "环境变量 / API Key 问题",
        "question": "运行项目时报错 API key not found，但是我已经创建了 .env 文件，请帮我结合项目文件和知识库分析。",
    },
    {
        "title": "缺失文件分析",
        "question": "请帮我分析这个项目中的 docker-compose.yml 为什么启动失败。",
    },
]


def run_agent(user_question: str) -> dict:
    return run_diagnosis(user_question)


def dedupe_list(items: list[str]) -> list[str]:
    result: list[str] = []
    for item in items:
        if item and item not in result:
            result.append(item)
    return result


def dedupe_text_sections(text: str) -> str:
    sections = [section.strip() for section in text.split("\n\n") if section.strip()]
    return "\n\n---\n\n".join(dedupe_list(sections))


def question_preview(question: str, limit: int = 34) -> str:
    return question[:limit] + "..." if len(question) > limit else question


def report_path_from_record(record: dict) -> str:
    raw_path = (
        record.get("report_path")
        or record.get("markdown_report_path")
        or record.get("report_file_path")
        or ""
    )
    if not raw_path:
        return ""

    try:
        project_root = Path(__file__).resolve().parent
        return str(Path(raw_path).resolve().relative_to(project_root)).replace("\\", "/")
    except Exception:
        return raw_path


def answer_summary(text: str, limit: int = 140) -> str:
    compact = " ".join(str(text or "").split())
    if not compact:
        return "暂无最终回答。"
    summary = compact[:limit] + ("..." if len(compact) > limit else "")
    return summary + "\n\n完整内容请查看 Markdown 报告。"


st.set_page_config(page_title="LangGraph 工程资料智能排障 Agent", layout="wide")

if "question" not in st.session_state:
    st.session_state.question = EXAMPLES[0]["question"]

with st.sidebar:
    st.header("项目简介")
    st.write("基于 LangGraph、工具调用、本地知识库、Chroma 向量检索和 LLM 的工程问题分析助手。")
    st.caption("支持证据检索、多轮重试、缺失实体识别、报告保存和历史回看。")

    st.header("示例问题")
    selected_example = st.selectbox(
        "选择示例问题",
        EXAMPLES,
        format_func=lambda item: item["title"],
    )
    st.caption(selected_example["question"])
    if st.button("使用示例问题"):
        st.session_state.question = selected_example["question"]

    st.header("最近历史记录")
    if st.button("清空历史记录"):
        try:
            clear_history()
            st.success("已清空")
            st.rerun()
        except Exception as exc:
            st.warning(f"清空失败：{exc}")

    try:
        history_records = load_history_records(limit=10)
        if not history_records:
            st.info("暂无历史记录，完成一次分析后会自动保存。")
        for record in history_records:
            status_icon = "✅" if record.get("context_enough", False) else "⚠️"
            title = (
                f"{record.get('timestamp', '')} | {record.get('task_type', '未知任务')} | "
                f"{question_preview(record.get('user_question', ''))} | {status_icon}"
            )
            with st.expander(title, expanded=False):
                st.markdown("**用户问题**")
                st.write(record.get("user_question", ""))
                st.markdown("**任务类型**")
                st.write(record.get("task_type", ""))
                st.markdown("**context_enough**")
                if record.get("context_enough", False):
                    st.success("True")
                else:
                    st.warning("False")
                st.markdown("**missing_entities**")
                missing_entities = record.get("missing_entities", [])
                if missing_entities:
                    st.warning(", ".join(missing_entities))
                else:
                    st.write("无")
                st.markdown("**重试次数**")
                st.write(f"{record.get('retry_count', 0)} / {record.get('max_retry', 2)}")
                st.markdown("**matched_files**")
                matched_files = record.get("matched_files", [])
                st.write(f"命中文件数量：{len(matched_files)}")
                for file_path in matched_files[:3]:
                    st.write(f"- {file_path}")
                if len(matched_files) > 3:
                    st.caption(f"还有 {len(matched_files) - 3} 个文件未显示")
                st.markdown("**tool_history 去重列表**")
                unique_tools = dedupe_list(record.get("tool_history", []))
                if unique_tools:
                    for tool_name in unique_tools:
                        st.write(f"- {tool_name}")
                else:
                    st.write("无")
                report_path = report_path_from_record(record)
                st.markdown("**报告文件路径**")
                st.write(report_path if report_path else "历史记录中暂无报告路径")
                st.markdown("**final_answer 摘要**")
                final_answer = record.get("final_answer", "")
                st.write(answer_summary(final_answer, limit=140))
    except Exception as exc:
        st.warning(f"读取历史记录失败：{exc}")

st.title("LangGraph 工程资料智能排障 Agent")
st.write("基于 LangGraph、工具调用、本地知识库和 LLM 的工程问题分析助手。")
st.caption("支持项目结构扫描、源码搜索、文件读取、知识库检索、Chroma 向量检索、多轮重试、证据不足判断和工程排障报告生成。")

user_question = st.text_area(
    "用户问题",
    key="question",
    height=110,
    placeholder="请输入一个工程报错或排障问题...",
)

run_button = st.button("开始分析", type="primary")

if not run_button:
    st.info("从左侧选择示例问题，或直接输入自己的工程问题，然后点击“开始分析”。")

if run_button:
    question = user_question.strip()
    if not question:
        st.warning("请先输入一个工程问题。")
    else:
        try:
            with st.spinner("Agent 正在检索项目证据、知识库和向量库，并生成分析报告..."):
                result = run_agent(question)

            history_path = ""
            report_path = ""
            try:
                history_path, report_path = save_run_outputs(result)
            except Exception as save_exc:
                st.warning(f"保存历史记录或报告失败，但 Agent 分析已完成：{save_exc}")

            retry_count = result.get("retry_count", 0)
            max_retry = result.get("max_retry", 2)
            context_enough = result.get("context_enough", False)
            missing_entities = result.get("missing_entities", [])
            matched_files = result.get("matched_files", [])

            st.subheader("Agent 核心状态")
            col1, col2, col3 = st.columns(3)

            with col1:
                st.metric("任务类型", result.get("task_type", "未识别"))
                st.metric("重试次数", f"{retry_count}/{max_retry}")

            with col2:
                if context_enough:
                    st.success("context_enough=True")
                else:
                    st.warning("context_enough=False")
                st.metric("是否触发重试", "是" if retry_count > 0 else "否")

            with col3:
                st.metric("命中文件数量", len(matched_files))
                if missing_entities:
                    st.warning(
                        "缺失关键实体："
                        + ", ".join(missing_entities)
                        + "\n\n存在未命中的关键实体，最终回答会受证据限制。"
                    )
                else:
                    st.success("缺失关键实体：无")

            st.subheader("最终分析报告")
            if report_path:
                st.success(f"Markdown 报告已保存：{report_path}")
            if history_path:
                st.caption(f"历史记录已写入：{history_path}")
            st.markdown(result.get("final_answer", "暂无最终回答。"))

            st.subheader("证据来源和执行轨迹")
            with st.expander("项目检索上下文 retrieved_context", expanded=False):
                st.text(result.get("retrieved_context", "暂无检索上下文。"))

            with st.expander("本地知识库检索结果 knowledge_context", expanded=False):
                knowledge_context = dedupe_text_sections(result.get("knowledge_context", ""))
                st.text(knowledge_context if knowledge_context else "未调用知识库或无知识库命中。")

            with st.expander("向量知识库检索结果 vector_context", expanded=False):
                vector_context = dedupe_text_sections(result.get("vector_context", ""))
                st.text(vector_context if vector_context else "未调用向量知识库或无向量召回。")

            with st.expander("工具调用去重视图", expanded=False):
                st.json(dedupe_list(result.get("tool_history", [])))

            with st.expander("完整工具调用记录 tool_history", expanded=False):
                st.json(result.get("tool_history", []))

            with st.expander("命中文件 matched_files", expanded=False):
                st.json(result.get("matched_files", []))

            with st.expander("向量知识库命中文件 vector_matched_files", expanded=False):
                st.json(result.get("vector_matched_files", []))

            with st.expander("查询历史 query_history", expanded=False):
                st.json(result.get("query_history", []))

            with st.expander("分析过程 analysis", expanded=False):
                st.text(result.get("analysis", "暂无分析过程。"))
            with st.expander("V2 调查计划", expanded=False):
                st.json(result.get("investigation_plan", []))
            with st.expander("V2 结构化证据", expanded=False):
                st.json(result.get("evidence", []))
            with st.expander("V2 工具执行状态", expanded=False):
                st.json(result.get("tool_results", []))
            with st.expander("V2 信息完整性", expanded=False):
                st.json({
                    "needs_clarification": result.get("needs_clarification", False),
                    "clarification_question": result.get("clarification_question", ""),
                    "missing_information": result.get("missing_information", []),
                })
        except Exception as exc:
            st.error(f"Agent 运行失败：{exc}")
