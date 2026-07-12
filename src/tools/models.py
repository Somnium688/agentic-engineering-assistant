from typing import Any, Literal, TypedDict


class ErrorInfo(TypedDict):
    error_type: str
    message: str
    recoverable: bool
    source: str
    details: dict[str, Any]


class ToolResult(TypedDict):
    tool_name: str
    parameters: dict[str, Any]
    status: Literal["success", "empty", "failed", "skipped"]
    content: str
    matched_sources: list[str]
    error: ErrorInfo | None
    started_at: str
    finished_at: str
    duration_ms: float
