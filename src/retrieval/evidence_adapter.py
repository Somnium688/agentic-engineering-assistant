import ast
import re
from typing import Any
from uuid import uuid4

from src.models.diagnosis import EvidenceItem
from src.tools.models import ToolResult


_LOCAL_LINE = re.compile(r"^(?P<source>.+\.(?:md|txt)):(?P<line>\d+):\s*(?P<content>.*)$", re.I)
_CODE_LINE = re.compile(
    r"^(?P<source>.+\.(?:py|md|txt|json|ya?ml|env|example|toml|ini|cfg|conf)):"
    r"(?P<line>\d+):\s*(?P<content>.*)$",
    re.I,
)
_NUMBERED_FILE_LINE = re.compile(r"^\s*(?P<line>\d+):(?:\s(?P<content>.*))?$")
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


def _project_item(
    *, source: str, locator: str, content: str, supports: list[str], tool_name: str,
    metadata: dict[str, Any] | None = None,
) -> EvidenceItem:
    return _item(
        source_type="project", source=source.replace("\\", "/"), locator=locator,
        content=content, relevance=None,
        metadata={"backend": "project_tool", "tool_name": tool_name,
                  "atomic_project_fragment": True, **(metadata or {})},
        supports=supports,
    )


def _code_search_evidence(content: str, supports: list[str]) -> list[EvidenceItem]:
    hits: list[tuple[str, int, str]] = []
    for raw_line in content.splitlines():
        match = _CODE_LINE.match(raw_line.strip())
        if match:
            hits.append((match.group("source").replace("\\", "/"),
                         int(match.group("line")), match.group("content").strip()))

    groups: list[list[tuple[str, int, str]]] = []
    for hit in hits:
        if groups and groups[-1][-1][0] == hit[0] and hit[1] <= groups[-1][-1][1] + 1:
            groups[-1].append(hit)
        else:
            groups.append([hit])

    items: list[EvidenceItem] = []
    for group in groups:
        source = group[0][0]
        start, end = group[0][1], group[-1][1]
        locator = f"line:{start}" if start == end else f"lines:{start}-{end}"
        fragment = "\n".join(f"{line}: {text}" for _, line, text in group)
        items.append(_project_item(
            source=source, locator=locator, content=fragment, supports=supports,
            tool_name="search_code_files", metadata={"line_start": start, "line_end": end},
        ))
    return items


def _file_evidence(content: str, supports: list[str], chunk_lines: int = 40) -> list[EvidenceItem]:
    lines = content.splitlines()
    if not lines or not lines[0].startswith("文件："):
        return []
    source = lines[0].removeprefix("文件：").strip().replace("\\", "/")
    numbered: list[tuple[int, str]] = []
    for raw_line in lines[1:]:
        match = _NUMBERED_FILE_LINE.match(raw_line)
        if match:
            numbered.append((int(match.group("line")), match.group("content") or ""))

    items: list[EvidenceItem] = []
    for offset in range(0, len(numbered), chunk_lines):
        chunk = numbered[offset:offset + chunk_lines]
        if not chunk:
            continue
        start, end = chunk[0][0], chunk[-1][0]
        locator = f"line:{start}" if start == end else f"lines:{start}-{end}"
        items.append(_project_item(
            source=source, locator=locator,
            content="\n".join(text for _, text in chunk).strip() or "(blank lines)",
            supports=supports, tool_name="read_text_file",
            metadata={"line_start": start, "line_end": end},
        ))
    return items


def _tree_evidence(result: ToolResult, supports: list[str]) -> list[EvidenceItem]:
    root = str(result.get("parameters", {}).get("root_dir", ".")).replace("\\", "/")
    lines = result["content"].splitlines()
    limited = lines[:120]
    if len(lines) > len(limited):
        limited.append(f"... directory tree truncated ({len(lines)} entries total)")
    return [_project_item(
        source="scan_project_tree", locator=f"root:{root}", content="\n".join(limited),
        supports=supports, tool_name="scan_project_tree",
        metadata={"root_dir": root, "entry_count": max(0, len(lines) - 1), "auxiliary": True},
    )]


def tool_result_to_evidence(result: ToolResult, supports: list[str] | None = None) -> list[EvidenceItem]:
    """Convert successful tool output into source-local, locatable Evidence items."""
    if result["status"] != "success":
        return []
    supports = supports or []
    if result["tool_name"] == "search_code_files":
        return _code_search_evidence(result["content"], supports)
    if result["tool_name"] == "read_text_file":
        return _file_evidence(result["content"], supports)
    if result["tool_name"] == "scan_project_tree":
        return _tree_evidence(result, supports)
    if result["tool_name"] == "search_knowledge_base":
        return _local_evidence(result["content"], supports)
    if result["tool_name"] == "search_vector_knowledge_base":
        return _vector_evidence(result["content"], supports)
    return []


def rag_result_to_evidence(result: ToolResult, supports: list[str] | None = None) -> list[EvidenceItem]:
    """Convert only successful RAG hits; empty/failed/skipped results are not evidence."""
    if result["tool_name"] not in {"search_knowledge_base", "search_vector_knowledge_base"}:
        return []
    return tool_result_to_evidence(result, supports)
