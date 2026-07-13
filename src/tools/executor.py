import json
import re
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Callable

from src.tools.code_search_tool import search_code_files
from src.tools.file_reader_tool import read_text_file
from src.tools.models import ErrorInfo, ToolResult
from src.tools.project_scanner_tool import scan_project_tree
from src.tools.rag_search_tool import search_knowledge_base
from src.tools.vector_rag_tool import search_vector_knowledge_base
from src.observability.trace import append_trace_event, fail_event, finish_event, start_event


TOOL_FUNCTIONS: dict[str, Callable[..., str]] = {
    "scan_project_tree": scan_project_tree,
    "search_code_files": search_code_files,
    "read_text_file": read_text_file,
    "search_knowledge_base": search_knowledge_base,
    "search_vector_knowledge_base": search_vector_knowledge_base,
}

ERROR_MARKERS = ("错误：", "失败：", "不存在", "只能读取", "只能搜索", "只能扫描", "缺少 ")
EMPTY_MARKERS = ("未找到", "没有匹配", "无向量召回", "结果：未找到")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def tool_call_key(tool_name: str, parameters: dict[str, Any]) -> str:
    return f"{tool_name}:{json.dumps(parameters, ensure_ascii=False, sort_keys=True, default=str)}"


def _sources(content: str) -> list[str]:
    sources: list[str] = []
    patterns = (
        re.compile(r"^文件：(.+)$"),
        re.compile(r"^source:\s*(.+)$"),
        re.compile(r"^([^\s:][^:]*\.(?:py|md|txt|json|ya?ml|env|example)):\d+:", re.I),
    )
    for line in content.splitlines():
        for pattern in patterns:
            match = pattern.match(line.strip())
            if match and match.group(1) not in sources:
                sources.append(match.group(1).strip())
                break
    return sources


def _classify_content(content: str) -> tuple[str, ErrorInfo | None]:
    stripped = content.strip()
    first_line = stripped.splitlines()[0] if stripped else ""
    diagnostic_prefix = "\n".join(stripped.splitlines()[:8])
    is_vector_failure = "向量知识库检索失败：" in diagnostic_prefix or "未找到 Chroma 向量库" in diagnostic_prefix
    if any(first_line.startswith(marker) for marker in ERROR_MARKERS) or is_vector_failure:
        lowered = diagnostic_prefix.lower()
        error_type = "timeout" if "timeout" in lowered else (
            "backend_unavailable" if "未找到 chroma" in lowered or "backend_unavailable" in lowered
            else "tool_error"
        )
        error: ErrorInfo = {
            "error_type": error_type,
            "message": first_line or "工具执行失败",
            "recoverable": True,
            "source": "tool_executor",
            "details": {},
        }
        return "failed", error
    if not stripped or any(first_line.startswith(marker) for marker in EMPTY_MARKERS):
        return "empty", None
    return "success", None


def execute_tool(
    tool_name: str,
    parameters: dict[str, Any],
    previous_results: list[ToolResult] | None = None,
    *, trace_events: list | None = None, trace_context: dict[str, str] | None = None,
    skip_reason: str | None = None,
) -> ToolResult:
    trace = None
    try:
        if trace_events is not None and trace_context:
            trace = start_event(**trace_context, event_type="tool", name=tool_name, input_summary=parameters)
    except Exception:
        trace = None
    started_at = _now()
    started = perf_counter()
    previous_results = previous_results or []
    if skip_reason:
        result = {
            "tool_name": tool_name, "parameters": parameters, "status": "skipped",
            "content": f"vector RAG skipped: {skip_reason}", "matched_sources": [],
            "error": None, "started_at": started_at, "finished_at": _now(),
            "duration_ms": round((perf_counter() - started) * 1000, 3),
        }
        if trace is not None:
            trace_events[:] = append_trace_event(
                trace_events, finish_event(trace, {"skip_reason": skip_reason}, status="skipped")
            )
        return result
    key = tool_call_key(tool_name, parameters)
    if any(tool_call_key(item["tool_name"], item["parameters"]) == key for item in previous_results):
        finished_at = _now()
        result = {
            "tool_name": tool_name, "parameters": parameters, "status": "skipped",
            "content": "相同工具和参数已在本次运行中执行，已跳过重复调用。", "matched_sources": [],
            "error": None, "started_at": started_at, "finished_at": finished_at,
            "duration_ms": round((perf_counter() - started) * 1000, 3),
        }
        if trace is not None:
            trace_events[:] = append_trace_event(trace_events, finish_event(trace, "duplicate call", status="skipped"))
        return result

    function = TOOL_FUNCTIONS.get(tool_name)
    if function is None:
        error: ErrorInfo = {
            "error_type": "unknown_tool", "message": f"未知工具：{tool_name}",
            "recoverable": False, "source": tool_name, "details": {"parameters": parameters},
        }
        result = {
            "tool_name": tool_name, "parameters": parameters, "status": "failed", "content": "",
            "matched_sources": [], "error": error, "started_at": started_at, "finished_at": _now(),
            "duration_ms": round((perf_counter() - started) * 1000, 3),
        }
        if trace is not None:
            trace_events[:] = append_trace_event(trace_events, fail_event(trace, error))
        return result
    try:
        content = function(**parameters)
        status, error = _classify_content(content)
    except Exception as exc:
        content = ""
        status = "failed"
        error = {
            "error_type": type(exc).__name__, "message": str(exc), "recoverable": True,
            "source": tool_name, "details": {"parameters": parameters},
        }
    result = {
        "tool_name": tool_name, "parameters": parameters, "status": status, "content": content,
        "matched_sources": _sources(content) if status == "success" else [], "error": error,
        "started_at": started_at, "finished_at": _now(),
        "duration_ms": round((perf_counter() - started) * 1000, 3),
    }
    if trace is not None:
        try:
            completed = fail_event(trace, error, content) if status == "failed" else finish_event(trace, {"status": status, "sources": result["matched_sources"]}, status=status)
            trace_events[:] = append_trace_event(trace_events, completed)
        except Exception:
            pass
    return result
