import json
from datetime import datetime
from pathlib import Path
from typing import Any
from src.core.version import APP_NAME, APP_VERSION


PROJECT_ROOT = Path(__file__).resolve().parents[2]
HISTORY_DIR = PROJECT_ROOT / "outputs" / "history"
REPORTS_DIR = PROJECT_ROOT / "outputs" / "reports"
HISTORY_FILE = HISTORY_DIR / "agent_history.jsonl"
MAX_PREVIEW_CHARS = 1200


def _now_timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def _safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _preview(value: Any, max_chars: int = MAX_PREVIEW_CHARS) -> str:
    text = str(value or "")
    return text[:max_chars] + "\n... 内容已截断" if len(text) > max_chars else text


def _record_from_state(state: dict[str, Any], timestamp: str) -> dict[str, Any]:
    return {
        "app_name": APP_NAME,
        "app_version": APP_VERSION,
        "schema_version": state.get("schema_version", "1.0"),
        "run_id": state.get("run_id", ""),
        "session_id": state.get("session_id", ""),
        "timestamp": timestamp,
        "user_question": state.get("user_question", ""),
        "task_type": state.get("task_type", ""),
        "context_enough": state.get("context_enough", False),
        "retry_count": state.get("retry_count", 0),
        "max_retry": state.get("max_retry", 2),
        "missing_entities": _safe_list(state.get("missing_entities", [])),
        "matched_files": _safe_list(state.get("matched_files", [])),
        "tool_history": _safe_list(state.get("tool_history", [])),
        "query_history": _safe_list(state.get("query_history", [])),
        "knowledge_context_preview": _preview(state.get("knowledge_context", "")),
        "vector_context_preview": _preview(state.get("vector_context", "")),
        "final_answer": state.get("final_answer", ""),
        "needs_clarification": state.get("needs_clarification", False),
        "missing_information": _safe_list(state.get("missing_information", [])),
        "confidence": state.get("confidence", 0.0),
        "risk_level": state.get("risk_level", "unknown"),
        "investigation_plan": _safe_list(state.get("investigation_plan", [])),
        "evidence": _safe_list(state.get("evidence", [])),
        "tool_results": _safe_list(state.get("tool_results", [])),
    }


def save_history_record(state: dict) -> str:
    """Append one Agent run to the JSONL history file."""
    timestamp = _now_timestamp()
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    record = _record_from_state(state, timestamp)
    if state.get("report_path"):
        record["report_path"] = state.get("report_path")

    with HISTORY_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")

    return str(HISTORY_FILE)


def load_history_records(limit: int = 20) -> list[dict]:
    """Load recent Agent history records from newest to oldest."""
    if not HISTORY_FILE.exists():
        return []

    records: list[dict] = []
    for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue

    return list(reversed(records[-limit:]))


def clear_history() -> None:
    """Clear saved history records."""
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text("", encoding="utf-8")


def save_markdown_report(state: dict) -> str:
    """Save a markdown report for one Agent run."""
    timestamp = _now_timestamp()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"report_{timestamp}.md"

    content = f"""# Agent 工程排障分析报告

App: {APP_NAME} v{APP_VERSION}

生成时间：{timestamp}

## 用户问题

{state.get("user_question", "")}

## 核心状态

- 任务类型：{state.get("task_type", "")}
- 当前上下文是否足够：{state.get("context_enough", False)}
- 重试次数：{state.get("retry_count", 0)} / {state.get("max_retry", 2)}
- 缺失关键实体：{", ".join(_safe_list(state.get("missing_entities", []))) or "无"}

## 工具调用记录

{json.dumps(_safe_list(state.get("tool_history", [])), ensure_ascii=False, indent=2)}

## 命中文件

{json.dumps(_safe_list(state.get("matched_files", [])), ensure_ascii=False, indent=2)}

## 查询历史

{json.dumps(_safe_list(state.get("query_history", [])), ensure_ascii=False, indent=2)}

## 本地知识库检索摘要

{_preview(state.get("knowledge_context", ""), max_chars=2000) or "未调用或无命中"}

## 向量知识库检索摘要

{_preview(state.get("vector_context", ""), max_chars=2000) or "未调用或无命中"}

## 最终回答

{state.get("final_answer", "")}
"""
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)


def save_run_outputs(state: dict) -> tuple[str, str]:
    """Save markdown report first, then persist history with the report path."""
    report_path = save_markdown_report(state)
    state["report_path"] = report_path
    state_with_report = {**state, "report_path": report_path}
    history_path = save_history_record(state_with_report)
    return history_path, report_path
