from collections.abc import Iterable
from typing import Any

from src.observability.models import EventMetric, RunMetrics, TraceEvent
from src.observability.trace import summarize

VALID_STATUSES = {"running", "success", "empty", "failed", "skipped"}


def _number(value: Any) -> tuple[float, bool]:
    try:
        number = float(value)
        if number < 0:
            return 0.0, False
        return number, True
    except (TypeError, ValueError, OverflowError):
        return 0.0, False


def _empty(run_id: str = "") -> RunMetrics:
    return {"run_id": run_id, "total_duration_ms": 0.0, "event_count": 0, "node_count": 0,
            "tool_call_count": 0, "tool_success_count": 0, "tool_empty_count": 0,
            "tool_failed_count": 0, "tool_skipped_count": 0, "llm_call_count": 0,
            "llm_success_count": 0, "llm_failed_count": 0, "storage_call_count": 0,
            "validation_call_count": 0, "error_count": 0, "warning_count": 0,
            "retry_count": 0, "fallback_used": False, "slowest_event": None, "slowest_tool": None,
            "event_type_counts": {}, "status_counts": {}, "tool_name_counts": {}, "node_name_counts": {}}


def _event_metric(event: dict[str, Any], duration: float, status: str) -> EventMetric:
    return {"event_id": summarize(event.get("event_id", ""), max_length=120),
            "event_type": summarize(event.get("event_type", "unknown"), max_length=40),
            "name": summarize(event.get("name", "unknown"), max_length=120),
            "status": status, "duration_ms": round(duration, 3)}


def _aggregate_one(events: list[dict[str, Any]], run_id: str) -> RunMetrics:
    metrics = _empty(run_id); seen: set[str] = set(); durations: list[float] = []; workflow_durations: list[float] = []
    for event in events:
        if not isinstance(event, dict):
            metrics["warning_count"] += 1; continue
        event_id = str(event.get("event_id") or "")
        if event_id and event_id in seen:
            metrics["warning_count"] += 1; continue
        if event_id: seen.add(event_id)
        event_type = str(event.get("event_type") or "unknown")
        raw_status = str(event.get("status") or "unknown")
        status = raw_status if raw_status in VALID_STATUSES else "invalid"
        duration, duration_valid = _number(event.get("duration_ms"))
        if not duration_valid or not event.get("finished_at"):
            metrics["warning_count"] += 1
        metrics["event_count"] += 1
        metrics["event_type_counts"][event_type] = metrics["event_type_counts"].get(event_type, 0) + 1
        metrics["status_counts"][status] = metrics["status_counts"].get(status, 0) + 1
        if status == "failed" or event.get("error"):
            metrics["error_count"] += 1
        if status == "invalid": metrics["warning_count"] += 1
        durations.append(duration)
        if event_type == "workflow": workflow_durations.append(duration)
        candidate = _event_metric(event, duration, status)
        if metrics["slowest_event"] is None or duration > metrics["slowest_event"]["duration_ms"]:
            metrics["slowest_event"] = candidate
        name = summarize(event.get("name", "unknown"), max_length=120)
        if event_type == "node":
            metrics["node_count"] += 1; metrics["node_name_counts"][name] = metrics["node_name_counts"].get(name, 0) + 1
        elif event_type == "tool":
            metrics["tool_call_count"] += 1; metrics["tool_name_counts"][name] = metrics["tool_name_counts"].get(name, 0) + 1
            key = f"tool_{status}_count"
            if key in metrics: metrics[key] += 1
            if metrics["slowest_tool"] is None or duration > metrics["slowest_tool"]["duration_ms"]: metrics["slowest_tool"] = candidate
        elif event_type == "llm":
            metrics["llm_call_count"] += 1
            if status == "success": metrics["llm_success_count"] += 1
            if status == "failed": metrics["llm_failed_count"] += 1; metrics["fallback_used"] = True
        elif event_type == "storage": metrics["storage_call_count"] += 1
        elif event_type == "validation": metrics["validation_call_count"] += 1
        metadata = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
        retry, _ = _number(metadata.get("retry_count", 0))
        metrics["retry_count"] += int(retry)
        if metadata.get("fallback_used") is True: metrics["fallback_used"] = True
    metrics["total_duration_ms"] = round(max(workflow_durations) if workflow_durations else sum(durations), 3)
    return metrics


def aggregate_run_metrics(trace_events: Iterable[TraceEvent] | None) -> RunMetrics | dict[str, RunMetrics]:
    """Aggregate one run, or explicitly group by run_id when multiple runs are supplied."""
    events = list(trace_events or []); groups: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        run_id = str(event.get("run_id") or "unknown") if isinstance(event, dict) else "unknown"
        groups.setdefault(run_id, []).append(event)
    if not groups: return _empty()
    aggregated = {run_id: _aggregate_one(items, run_id) for run_id, items in groups.items()}
    return next(iter(aggregated.values())) if len(aggregated) == 1 else aggregated


def build_run_summary(metrics: RunMetrics) -> str:
    slow = metrics.get("slowest_event")
    slow_text = f"; slowest={slow['event_type']}:{slow['name']} {slow['duration_ms']:.3f}ms" if slow else ""
    return (f"run {metrics.get('run_id') or 'unknown'}: {metrics.get('event_count', 0)} events, "
            f"{metrics.get('total_duration_ms', 0):.3f}ms, nodes={metrics.get('node_count', 0)}, "
            f"tools={metrics.get('tool_call_count', 0)}, llm={metrics.get('llm_call_count', 0)}, "
            f"errors={metrics.get('error_count', 0)}, warnings={metrics.get('warning_count', 0)}{slow_text}")


def aggregate_session_metrics(states_or_traces: Iterable[Any] | None) -> dict[str, Any]:
    """Aggregate states or trace lists into per-run and session totals without inspecting business content."""
    runs: dict[str, RunMetrics] = {}
    for item in states_or_traces or []:
        if isinstance(item, dict) and isinstance(item.get("runs"), dict):
            runs.update(item["runs"]); continue
        if isinstance(item, dict) and "event_count" in item and "run_id" in item:
            runs[str(item["run_id"])] = item; continue
        traces = item.get("trace_events", []) if isinstance(item, dict) else item
        grouped = aggregate_run_metrics(traces)
        if isinstance(grouped, dict) and "event_count" in grouped:
            if grouped.get("run_id"): runs[str(grouped["run_id"])] = grouped
        elif isinstance(grouped, dict): runs.update(grouped)
    totals = _empty("")
    for metric in runs.values():
        for key in ("total_duration_ms", "event_count", "node_count", "tool_call_count", "tool_success_count",
                    "tool_empty_count", "tool_failed_count", "tool_skipped_count", "llm_call_count", "llm_success_count",
                    "llm_failed_count", "storage_call_count", "validation_call_count", "error_count", "warning_count", "retry_count"):
            totals[key] += metric.get(key, 0)
        totals["fallback_used"] = totals["fallback_used"] or metric.get("fallback_used", False)
        for key in ("event_type_counts", "status_counts", "tool_name_counts", "node_name_counts"):
            for name, count in metric.get(key, {}).items(): totals[key][name] = totals[key].get(name, 0) + count
        for key in ("slowest_event", "slowest_tool"):
            candidate = metric.get(key)
            if candidate and (totals[key] is None or candidate["duration_ms"] > totals[key]["duration_ms"]): totals[key] = candidate
    totals["total_duration_ms"] = round(totals["total_duration_ms"], 3)
    return {"run_count": len(runs), "runs": runs, "totals": totals}
