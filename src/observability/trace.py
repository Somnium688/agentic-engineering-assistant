import json
import re
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from src.observability.models import EventType, TraceEvent

from src.core.config import DEFAULT_TRACE_SUMMARY_LIMIT

MAX_SUMMARY_LENGTH = DEFAULT_TRACE_SUMMARY_LIMIT
_SECRET_KEY = re.compile(r"(?:api[_-]?key|token|secret|password|authorization)", re.I)
_SECRET_VALUE = re.compile(r"(?i)((?:api[_-]?key|token|secret|password|authorization)\s*[:=]\s*)(?:bearer\s+)?[^\s,;]+")
_BEARER = re.compile(r"(?i)bearer\s+[a-z0-9._~+/=-]+")
_ENV_LINE = re.compile(r"(?im)^([A-Z][A-Z0-9_]*(?:API_KEY|TOKEN|SECRET|PASSWORD)\s*=).*$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): "[REDACTED]" if _SECRET_KEY.search(str(k)) else _safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(item) for item in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    text = str(value)
    text = _ENV_LINE.sub(r"\1[REDACTED]", text)
    text = _SECRET_VALUE.sub(r"\1[REDACTED]", text)
    return _BEARER.sub("Bearer [REDACTED]", text)


def summarize(value: Any, *, max_length: int = MAX_SUMMARY_LENGTH) -> str:
    try:
        safe = _safe(value)
        text = safe if isinstance(safe, str) else json.dumps(safe, ensure_ascii=False, default=str, sort_keys=True)
    except Exception:
        text = "[UNAVAILABLE]"
    text = " ".join(text.split())
    limit = max(0, max_length)
    return text if len(text) <= limit else text[: max(0, limit - 1)] + "…"


def start_event(*, run_id: str, session_id: str, turn_id: str, event_type: EventType,
                name: str, input_summary: Any = "", metadata: dict[str, Any] | None = None) -> TraceEvent:
    return {"event_id": str(uuid4()), "run_id": run_id, "session_id": session_id, "turn_id": turn_id,
            "event_type": event_type, "name": name, "status": "running", "started_at": _now(),
            "finished_at": None, "duration_ms": None, "input_summary": summarize(input_summary),
            "output_summary": "", "error": None, "metadata": _safe(metadata or {})}


def finish_event(event: TraceEvent, output_summary: Any = "", *, status: str = "success") -> TraceEvent:
    result = deepcopy(event); finished = _now()
    started = datetime.fromisoformat(result["started_at"])
    result.update(status=status, finished_at=finished,
                  duration_ms=max(0.0, round((datetime.fromisoformat(finished) - started).total_seconds() * 1000, 3)),
                  output_summary=summarize(output_summary), error=None)
    return result


def fail_event(event: TraceEvent, error: Any, output_summary: Any = "") -> TraceEvent:
    result = finish_event(event, output_summary, status="failed")
    result["error"] = summarize(error)
    return result


def append_trace_event(events: list[TraceEvent] | None, event: TraceEvent) -> list[TraceEvent]:
    try:
        return [*(events or []), deepcopy(event)]
    except Exception:
        return list(events or [])


def summarize_trace(events: list[TraceEvent] | None) -> dict[str, Any]:
    items = events or []
    by_type: dict[str, int] = {}; by_status: dict[str, int] = {}
    for item in items:
        by_type[item.get("event_type", "unknown")] = by_type.get(item.get("event_type", "unknown"), 0) + 1
        by_status[item.get("status", "unknown")] = by_status.get(item.get("status", "unknown"), 0) + 1
    return {"total_events": len(items), "by_type": by_type, "by_status": by_status,
            "duration_ms": round(sum(float(item.get("duration_ms") or 0) for item in items), 3)}
