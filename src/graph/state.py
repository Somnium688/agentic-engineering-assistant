from typing import Any, TypedDict

from src.models.diagnosis import EvidenceItem, InvestigationStep
from src.models.session import SessionMessage
from src.tools.models import ErrorInfo, ToolResult
from src.observability.models import TraceEvent


class EngineeringAssistantState(TypedDict):
    """Shared state passed between LangGraph nodes."""

    user_question: str
    task_type: str
    retrieved_context: str
    knowledge_context: str
    vector_context: str
    analysis: str
    final_answer: str
    tool_history: list[str]
    matched_files: list[str]
    vector_matched_files: list[str]
    key_entities: list[str]
    missing_entities: list[str]
    search_query: str
    query_history: list[str]
    retry_count: int
    max_retry: int
    context_enough: bool
    schema_version: str
    run_id: str
    session_id: str
    turn_id: str
    turn_index: int
    messages: list[SessionMessage]
    current_user_input: str
    accumulated_symptoms: list[str]
    accumulated_environment: dict[str, Any]
    accumulated_missing_information: list[str]
    confirmed_facts: list[str]
    eliminated_causes: list[str]
    user_actions: list[str]
    pending_question: str
    awaiting_user_input: bool
    previous_run_id: str | None
    answered_pending_question: str
    turn_context: dict[str, Any]
    normalized_question: str
    fault_category: str
    symptoms: list[str]
    environment: dict[str, Any]
    missing_information: list[str]
    needs_clarification: bool
    clarification_question: str
    investigation_plan: list[InvestigationStep]
    current_step_index: int
    tool_results: list[ToolResult]
    evidence: list[EvidenceItem]
    evidence_top_k: int
    errors: list[ErrorInfo]
    confidence: float
    risk_level: str
    node_history: list[str]
    execution_budget: dict[str, int]
    started_at: str
    trace_events: list[TraceEvent]
    trace_summary: dict[str, Any]
    run_metrics: dict[str, Any]
    session_metrics: dict[str, Any]
