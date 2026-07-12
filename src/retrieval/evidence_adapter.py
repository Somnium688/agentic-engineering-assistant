import ast
import re
from typing import Any
from uuid import uuid4

from src.models.diagnosis import EvidenceItem
from src.tools.models import ToolResult


_LOCAL_LINE = re.compile(r"^(?P<source>.+\.(?:md|txt)):(?P<line>\d+):\s*(?P<content>.*)$", re.I)
_VECTOR_BLOCK = re.compile(
    r"^source:\s*(?P<source>.+?)\n"
    r"score:\s*(?P<score>.+?)\n"
    r"metadata:\s*(?P<metadata>\{.*?\})\n"
    r"[^:\n]+:\s*\n(?P<content>.*)$",
    re.M | re.S,
)


def _item(
    *, source_type: str, source: str, locator: str | None, content: str,
    relevance: float | None, metadata: dict[str, Any], supports: list[str],
) -> EvidenceItem:
    return {
        "evidence_id": str(uuid4()),
        "citation_id": "",
        "source_type": source_type,  # type: ignore[typeddict-item]
        "source": source,
        "locator": locator,
        "content": content,
        "relevance": relevance,
        "status": "unreviewed",
        "supports": supports,
        "metadata": metadata,
    }


def _local_evidence(content: str, supports: list[str]) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    for raw_line in content.splitlines():
        match = _LOCAL_LINE.match(raw_line.strip())
        if not match:
            continue
        line = int(match.group("line"))
        items.append(_item(
            source_type="local_kb",
            source=match.group("source").replace("\\", "/"),
            locator=f"line:{line}",
            content=match.group("content").strip(),
            relevance=None,
            metadata={"backend": "keyword", "line": line},
            supports=supports,
        ))
    return items


def _vector_locator(metadata: dict[str, Any]) -> str | None:
    for key in ("locator", "page", "page_number", "chunk_id", "start_index"):
        value = metadata.get(key)
        if value is not None and str(value).strip():
            return f"{key}:{value}"
    return None


def _vector_evidence(content: str, supports: list[str]) -> list[EvidenceItem]:
    items: list[EvidenceItem] = []
    for raw_block in re.split(r"\n\s*---\s*\n", content):
        # Drop the human-readable document heading while retaining the stable fields.
        block = re.sub(r"^.*?\d+\s*\n(?=source:)", "", raw_block, count=1, flags=re.S)
        match = _VECTOR_BLOCK.search(block.strip())
        if not match:
            continue
        try:
            parsed = ast.literal_eval(match.group("metadata"))
            metadata = dict(parsed) if isinstance(parsed, dict) else {}
        except (ValueError, SyntaxError):
            metadata = {}
        try:
            raw_score = float(match.group("score"))
        except ValueError:
            raw_score = None
        # Chroma's API exposes a distance. Preserve it, and map it monotonically to
        # a common 0..1 relevance without filtering or changing result order.
        relevance = 1.0 / (1.0 + max(raw_score, 0.0)) if raw_score is not None else None
        normalized_metadata = {**metadata, "backend": "chroma", "raw_score": raw_score,
                               "score_semantics": "distance_lower_is_better"}
        source = match.group("source").strip()
        items.append(_item(
            source_type="vector_kb", source=source,
            locator=_vector_locator(metadata), content=match.group("content").strip(),
            relevance=relevance, metadata=normalized_metadata, supports=supports,
        ))
    return items


def rag_result_to_evidence(result: ToolResult, supports: list[str] | None = None) -> list[EvidenceItem]:
    """Convert only successful RAG hits; empty/failed/skipped results are not evidence."""
    if result["status"] != "success":
        return []
    supports = supports or []
    if result["tool_name"] == "search_knowledge_base":
        return _local_evidence(result["content"], supports)
    if result["tool_name"] == "search_vector_knowledge_base":
        return _vector_evidence(result["content"], supports)
    return []
