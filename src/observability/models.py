from typing import Any, Literal, TypedDict

EventType = Literal["workflow", "node", "tool", "llm", "storage", "validation"]
EventStatus = Literal["running", "success", "empty", "failed", "skipped"]


class TraceEvent(TypedDict):
    event_id: str
    run_id: str
    session_id: str
    turn_id: str
    event_type: EventType
    name: str
    status: EventStatus
    started_at: str
    finished_at: str | None
    duration_ms: float | None
    input_summary: str
    output_summary: str
    error: str | None
    metadata: dict[str, Any]


class EventMetric(TypedDict):
    event_id: str
    event_type: str
    name: str
    status: str
    duration_ms: float


class RunMetrics(TypedDict):
    run_id: str
    total_duration_ms: float
    event_count: int
    node_count: int
    tool_call_count: int
    tool_success_count: int
    tool_empty_count: int
    tool_failed_count: int
    tool_skipped_count: int
    llm_call_count: int
    llm_success_count: int
    llm_failed_count: int
    storage_call_count: int
    validation_call_count: int
    error_count: int
    warning_count: int
    retry_count: int
    fallback_used: bool
    slowest_event: EventMetric | None
    slowest_tool: EventMetric | None
    event_type_counts: dict[str, int]
    status_counts: dict[str, int]
    tool_name_counts: dict[str, int]
    node_name_counts: dict[str, int]
