from typing import Any, Literal, TypedDict


class EvidenceItem(TypedDict):
    evidence_id: str
    citation_id: str
    source_type: Literal["project", "local_kb", "vector_kb", "user"]
    source: str
    locator: str | None
    content: str
    relevance: float | None
    status: Literal["accepted", "rejected", "unreviewed"]
    supports: list[str]
    metadata: dict[str, Any]


class InvestigationStep(TypedDict):
    step_id: str
    objective: str
    tool_name: str
    parameters: dict[str, Any]
    status: Literal["pending", "running", "done", "failed", "skipped"]
    result_summary: str
