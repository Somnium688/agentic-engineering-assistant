from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
from uuid import uuid4

from src.graph.workflow import build_workflow
from src.evidence.config import DEFAULT_EVIDENCE_RANKING_CONFIG
from src.models.session import (
    append_assistant_turn, build_turn_context, create_session_state, merge_user_turn,
)
from src.storage.session_store import load_session_state, save_session_state
from src.observability.trace import append_trace_event, fail_event, finish_event, start_event, summarize_trace
from src.observability.metrics import aggregate_run_metrics, aggregate_session_metrics
from src.core.config import DEFAULT_MAX_TOOL_CALLS
from src.core.version import APP_VERSION, STATE_SCHEMA_VERSION


SCHEMA_VERSION = STATE_SCHEMA_VERSION


def build_initial_state(
    user_question: str,
    *,
    session_id: str | None = None,
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    session_state = create_session_state(user_question, session_id=session_id)
    return {
        "user_question": user_question, "task_type": "", "retrieved_context": "",
        "knowledge_context": "", "vector_context": "", "analysis": "", "final_answer": "",
        "tool_history": [], "matched_files": [], "vector_matched_files": [], "key_entities": [],
        "missing_entities": [], "search_query": "", "query_history": [], "retry_count": 0,
        "max_retry": 2, "context_enough": False, "schema_version": SCHEMA_VERSION,
        "app_version": APP_VERSION,
        "run_id": str(uuid4()), **session_state,
        "answered_pending_question": "", "turn_context": {},
        "normalized_question": "", "fault_category": "", "symptoms": [], "environment": {},
        "missing_information": [], "needs_clarification": False, "clarification_question": "",
        "investigation_plan": [], "current_step_index": 0, "tool_results": [], "evidence": [],
        "evidence_top_k": DEFAULT_EVIDENCE_RANKING_CONFIG.prompt_top_k,
        "errors": [], "confidence": 0.0, "risk_level": "unknown", "node_history": [],
        "execution_budget": {"max_tool_calls": max_tool_calls, "tool_calls_used": 0},
        "started_at": now,
        "trace_events": [], "trace_summary": {}, "run_metrics": {}, "session_metrics": {},
    }


@lru_cache(maxsize=2)
def get_compiled_workflow(version: str = "v2"):
    return build_workflow(version=version)


def run_diagnosis(
    user_question: str,
    *,
    previous_state: dict[str, Any] | None = None,
    session_id: str | None = None,
    version: str = "v2",
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
    persist: bool = False,
    session_store_path: str | None = None,
) -> dict[str, Any]:
    """Run a new diagnosis turn or continue from an explicitly supplied prior State."""
    app = get_compiled_workflow(version)
    previous_session_metrics = (previous_state or {}).get("session_metrics", {})
    if previous_state is None:
        state = build_initial_state(user_question, session_id=session_id, max_tool_calls=max_tool_calls)
    else:
        previous_session_id = previous_state.get("session_id")
        if session_id and previous_session_id and session_id != previous_session_id:
            raise ValueError("session_id does not match previous_state")
        answered_pending = bool(previous_state.get("awaiting_user_input") and user_question.strip())
        state = merge_user_turn(
            previous_state, user_question,
            confirmed_facts=[user_question.strip()] if answered_pending else None,
        )
        state.update({
            "schema_version": SCHEMA_VERSION, "app_version": APP_VERSION,
            "task_type": "", "normalized_question": "", "analysis": "", "final_answer": "",
            "missing_entities": [], "search_query": "", "query_history": [], "retry_count": 0,
            "context_enough": False, "missing_information": [], "needs_clarification": False,
            "clarification_question": "", "investigation_plan": [], "current_step_index": 0,
            "tool_results": [], "node_history": [], "confidence": 0.0, "risk_level": "unknown",
            "retrieved_context": "", "knowledge_context": "", "vector_context": "",
            "matched_files": [], "vector_matched_files": [],
            "execution_budget": {"max_tool_calls": max_tool_calls, "tool_calls_used": 0},
            "started_at": datetime.now(timezone.utc).isoformat(),
            "trace_events": [], "trace_summary": {}, "run_metrics": {}, "session_metrics": {},
        })
        if answered_pending:
            state["evidence"] = [*state.get("evidence", []), {
                "evidence_id": str(uuid4()), "citation_id": "", "source_type": "user",
                "source": f"user:{state['session_id']}", "locator": f"turn:{state['turn_id']}",
                "content": user_question.strip(), "relevance": None, "status": "unreviewed",
                "supports": [state.get("fault_category", "")],
                "metadata": {"turn_id": state["turn_id"], "answered_pending_question": True},
            }]
        if previous_state.get("_trace_restored_from_sqlite"):
            restored = start_event(run_id=state["run_id"], session_id=state["session_id"], turn_id=state["turn_id"],
                                   event_type="storage", name="sqlite_restore", input_summary={"session_id": state["session_id"]})
            state["trace_events"] = append_trace_event(state.get("trace_events"), finish_event(restored, "restored"))
    state["turn_context"] = build_turn_context(state)
    workflow_event = start_event(run_id=state["run_id"], session_id=state["session_id"], turn_id=state["turn_id"],
                                 event_type="workflow", name=f"diagnosis_{version}", input_summary=user_question)
    state["trace_events"] = append_trace_event(state.get("trace_events"), workflow_event)
    try:
        result = app.invoke(state)
        events = list(result.get("trace_events", []))
        events = [event for event in events if event.get("event_id") != workflow_event["event_id"]]
        result["trace_events"] = append_trace_event(events, finish_event(workflow_event, {"final_answer": result.get("final_answer", "")}))
    except Exception as exc:
        state["trace_events"] = append_trace_event(state.get("trace_events"), fail_event(workflow_event, exc))
        state["trace_summary"] = summarize_trace(state["trace_events"])
        raise
    accumulated_missing = list(dict.fromkeys([
        *result.get("accumulated_missing_information", []), *result.get("missing_information", []),
    ]))
    result["accumulated_missing_information"] = accumulated_missing
    pending = result.get("clarification_question", "") if result.get("needs_clarification") else None
    result = append_assistant_turn(result, result.get("final_answer", ""), pending_question=pending)
    result["turn_context"] = build_turn_context(result)
    try:
        result["run_metrics"] = aggregate_run_metrics(result.get("trace_events", []))
        result["session_metrics"] = aggregate_session_metrics([previous_session_metrics, result["run_metrics"]])
    except Exception:
        result["run_metrics"] = {}; result["session_metrics"] = previous_session_metrics or {}
    if persist:
        storage_event = start_event(run_id=result["run_id"], session_id=result["session_id"], turn_id=result["turn_id"],
                                    event_type="storage", name="sqlite_save", input_summary={"session_id": result["session_id"]})
        try:
            result["trace_events"] = append_trace_event(result.get("trace_events"), finish_event(storage_event, "saved"))
            result["trace_summary"] = summarize_trace(result.get("trace_events"))
            result["run_metrics"] = aggregate_run_metrics(result.get("trace_events", []))
            result["session_metrics"] = aggregate_session_metrics([previous_session_metrics, result["run_metrics"]])
            save_session_state(result, db_path=session_store_path)
        except Exception as exc:
            result["trace_events"] = [event for event in result.get("trace_events", []) if event.get("event_id") != storage_event["event_id"]]
            result["trace_events"] = append_trace_event(result.get("trace_events"), fail_event(storage_event, exc))
            errors = list(result.get("errors", []))
            errors.append({
                "error_type": "session_store_error", "message": str(exc), "recoverable": True,
                "source": "session_store", "details": {"session_id": result.get("session_id", "")},
            })
            result["errors"] = errors
    result["trace_summary"] = summarize_trace(result.get("trace_events"))
    try:
        result["run_metrics"] = aggregate_run_metrics(result.get("trace_events", []))
        result["session_metrics"] = aggregate_session_metrics([previous_session_metrics, result["run_metrics"]])
    except Exception:
        pass
    return result


def resume_diagnosis(
    session_id: str,
    user_input: str,
    *,
    version: str = "v2",
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
    persist: bool = True,
    session_store_path: str | None = None,
) -> dict[str, Any]:
    """Explicitly load a local checkpoint and continue it as the next diagnosis turn."""
    previous_state = load_session_state(session_id, db_path=session_store_path)
    previous_state["_trace_restored_from_sqlite"] = True
    return run_diagnosis(
        user_input, previous_state=previous_state, session_id=session_id, version=version,
        max_tool_calls=max_tool_calls, persist=persist, session_store_path=session_store_path,
    )
