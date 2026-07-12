from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
from uuid import uuid4

from src.graph.workflow import build_workflow
from src.evidence.config import DEFAULT_EVIDENCE_RANKING_CONFIG


SCHEMA_VERSION = "2.0"


def build_initial_state(
    user_question: str,
    *,
    session_id: str | None = None,
    max_tool_calls: int = 8,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "user_question": user_question, "task_type": "", "retrieved_context": "",
        "knowledge_context": "", "vector_context": "", "analysis": "", "final_answer": "",
        "tool_history": [], "matched_files": [], "vector_matched_files": [], "key_entities": [],
        "missing_entities": [], "search_query": "", "query_history": [], "retry_count": 0,
        "max_retry": 2, "context_enough": False, "schema_version": SCHEMA_VERSION,
        "run_id": str(uuid4()), "session_id": session_id or str(uuid4()),
        "normalized_question": "", "fault_category": "", "symptoms": [], "environment": {},
        "missing_information": [], "needs_clarification": False, "clarification_question": "",
        "investigation_plan": [], "current_step_index": 0, "tool_results": [], "evidence": [],
        "evidence_top_k": DEFAULT_EVIDENCE_RANKING_CONFIG.prompt_top_k,
        "errors": [], "confidence": 0.0, "risk_level": "unknown", "node_history": [],
        "execution_budget": {"max_tool_calls": max_tool_calls, "tool_calls_used": 0},
        "started_at": now,
    }


@lru_cache(maxsize=2)
def get_compiled_workflow(version: str = "v2"):
    return build_workflow(version=version)


def run_diagnosis(
    user_question: str,
    *,
    session_id: str | None = None,
    version: str = "v2",
    max_tool_calls: int = 8,
) -> dict[str, Any]:
    app = get_compiled_workflow(version)
    return app.invoke(build_initial_state(user_question, session_id=session_id, max_tool_calls=max_tool_calls))
