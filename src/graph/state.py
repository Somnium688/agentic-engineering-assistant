from typing import TypedDict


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
