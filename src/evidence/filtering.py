import re
from copy import deepcopy

from src.evidence.config import DEFAULT_EVIDENCE_FILTER_CONFIG, EvidenceFilterConfig
from src.evidence.normalization import normalize_content, normalize_source
from src.models.diagnosis import EvidenceItem


_INVALID_SOURCES = {"", "unknown", "unknown source", "未知来源"}


def query_tokens(query: str) -> set[str]:
    """Extract deterministic Latin tokens and CJK bigrams for local-KB validation."""
    lowered = query.casefold()
    tokens = {token for token in re.findall(r"[a-z0-9_.-]+", lowered) if len(token) >= 2}
    for run in re.findall(r"[\u4e00-\u9fff]+", lowered):
        if len(run) == 1:
            tokens.add(run)
        else:
            tokens.update(run[index:index + 2] for index in range(len(run) - 1))
    return tokens


def _source_matches_entity(source: str, entity: str) -> bool:
    normalized = normalize_source(source)
    target = normalize_source(entity)
    return normalized == target or normalized.endswith("/" + target)


def _rejection_reasons(
    item: EvidenceItem,
    *,
    query: str,
    explicit_file_entities: list[str],
    config: EvidenceFilterConfig,
) -> list[str]:
    reasons: list[str] = []
    content = normalize_content(item.get("content", ""))
    source = normalize_source(item.get("source", ""))
    metadata = item.get("metadata", {})

    if not content:
        reasons.append("empty_content")
    if source in _INVALID_SOURCES:
        reasons.append("invalid_source")
    if metadata.get("tool_failed") is True or metadata.get("tool_status") == "failed":
        reasons.append("tool_failed")

    source_types = set(metadata.get("source_types", [])) | {item.get("source_type")}
    merged_sources = metadata.get("merged_sources", []) or []
    all_sources = [item.get("source", ""), *merged_sources]
    if "project" in source_types and explicit_file_entities:
        if not any(_source_matches_entity(candidate, entity)
                   for candidate in all_sources for entity in explicit_file_entities):
            reasons.append("explicit_entity_not_matched")
    elif source_types & {"local_kb", "vector_kb"} and content and source not in _INVALID_SOURCES:
        tokens = query_tokens(query)
        searchable = f"{' '.join(str(value) for value in all_sources)} {content}".casefold()
        matches = sum(token in searchable for token in tokens)
        local_passes = "local_kb" in source_types and (
            not tokens or matches >= config.local_kb_min_token_matches
        )
        relevance = item.get("relevance")
        vector_passes = "vector_kb" in source_types and (
            relevance is not None and relevance >= config.vector_min_relevance
        )
        if "local_kb" in source_types and not local_passes:
            reasons.append("query_token_not_matched")
        if "vector_kb" in source_types and not vector_passes:
            reasons.append("below_relevance_threshold")
        if local_passes or vector_passes:
            reasons = [reason for reason in reasons
                       if reason not in {"query_token_not_matched", "below_relevance_threshold"}]
    return reasons


def filter_evidence(
    items: list[EvidenceItem],
    *,
    query: str,
    explicit_file_entities: list[str] | None = None,
    config: EvidenceFilterConfig = DEFAULT_EVIDENCE_FILTER_CONFIG,
) -> list[EvidenceItem]:
    """Review evidence in place order, retaining rejected items with explainable reasons."""
    reviewed: list[EvidenceItem] = []
    for original in items:
        item = deepcopy(original)
        reasons = _rejection_reasons(
            item, query=query, explicit_file_entities=explicit_file_entities or [], config=config,
        )
        metadata = dict(item.get("metadata", {}))
        metadata["rejection_reasons"] = reasons
        item["metadata"] = metadata
        item["status"] = "rejected" if reasons else "accepted"
        reviewed.append(item)
    return reviewed
