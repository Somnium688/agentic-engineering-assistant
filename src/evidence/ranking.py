from copy import deepcopy
from typing import Any

from src.evidence.config import DEFAULT_EVIDENCE_RANKING_CONFIG, EvidenceRankingConfig
from src.evidence.normalization import normalize_content, normalize_source
from src.models.diagnosis import EvidenceItem


def _matches_explicit_entity(item: EvidenceItem, entities: list[str]) -> bool:
    sources = [item.get("source", ""), *item.get("metadata", {}).get("merged_sources", [])]
    for source in sources:
        normalized_source = normalize_source(str(source))
        for entity in entities:
            normalized_entity = normalize_source(entity)
            if normalized_source == normalized_entity or normalized_source.endswith("/" + normalized_entity):
                return True
    return False


def _cross_source_support_count(item: EvidenceItem) -> int:
    metadata = item.get("metadata", {})
    sources = {normalize_source(str(value)) for value in metadata.get("merged_sources", []) if value}
    sources.add(normalize_source(item.get("source", "")))
    backends = {str(value) for value in metadata.get("backends", []) if value}
    if metadata.get("backend"):
        backends.add(str(metadata["backend"]))
    source_types = {str(value) for value in metadata.get("source_types", []) if value}
    source_types.add(str(item.get("source_type", "")))
    return max(len({value for value in sources if value}), len(backends), len(source_types), 1)


def _rank_details(
    item: EvidenceItem, entities: list[str], config: EvidenceRankingConfig,
) -> tuple[float, dict[str, Any], int]:
    source_type = item.get("source_type")
    base = {
        "project": config.project_base, "local_kb": config.local_kb_base,
        "vector_kb": config.vector_kb_base, "user": config.user_base,
    }.get(source_type, 0.0)
    tool_name = item.get("metadata", {}).get("tool_name")
    direct_project = source_type == "project" and tool_name in config.direct_project_tools
    explicit_match = source_type == "project" and _matches_explicit_entity(item, entities)
    relevance = item.get("relevance")
    relevance_value = max(0.0, min(float(relevance), 1.0)) if relevance is not None else 0.0
    has_locator = bool(item.get("locator"))
    has_content = bool(normalize_content(item.get("content", "")))
    support_count = _cross_source_support_count(item)
    factors: dict[str, Any] = {
        "source_type_base": base,
        "direct_project": direct_project,
        "explicit_entity_match": explicit_match,
        "relevance": relevance_value,
        "has_locator": has_locator,
        "has_content": has_content,
        "cross_source_support_count": support_count,
    }
    score = (
        base
        + (config.direct_project_bonus if direct_project else 0.0)
        + (config.explicit_entity_bonus if explicit_match else 0.0)
        + relevance_value * config.relevance_weight
        + (config.locator_bonus if has_locator else 0.0)
        + (config.nonempty_content_bonus if has_content else 0.0)
        + max(0, support_count - 1) * config.cross_source_bonus
    )
    return round(score, 6), factors, support_count


def rank_evidence(
    items: list[EvidenceItem],
    *,
    explicit_file_entities: list[str] | None = None,
    config: EvidenceRankingConfig = DEFAULT_EVIDENCE_RANKING_CONFIG,
) -> list[EvidenceItem]:
    """Rank reviewed evidence deterministically and regenerate citations after sorting."""
    decorated: list[tuple[int, float, int, EvidenceItem]] = []
    status_order = {"accepted": 0, "unreviewed": 1, "rejected": 2}
    for original_index, original in enumerate(items):
        item = deepcopy(original)
        score, factors, support_count = _rank_details(item, explicit_file_entities or [], config)
        metadata = dict(item.get("metadata", {}))
        metadata.update({"rank_score": score, "rank_factors": factors,
                         "cross_source_support_count": support_count})
        item["metadata"] = metadata
        decorated.append((status_order.get(item.get("status", "unreviewed"), 1), -score, original_index, item))
    decorated.sort(key=lambda value: value[:3])
    ranked = [value[3] for value in decorated]
    for index, item in enumerate(ranked, start=1):
        item["citation_id"] = f"E{index}"
    return ranked


def accepted_evidence_for_prompt(
    items: list[EvidenceItem],
    *,
    top_k: int | None = None,
    config: EvidenceRankingConfig = DEFAULT_EVIDENCE_RANKING_CONFIG,
) -> list[EvidenceItem]:
    """Select accepted evidence from an already ranked list without mutating State."""
    limit = config.prompt_top_k if top_k is None else max(0, top_k)
    return [item for item in items if item.get("status") == "accepted"][:limit]


def prioritize_evidence_coverage(
    items: list[EvidenceItem],
    coverage: list[tuple[str, tuple[str, ...], tuple[str, ...]]],
) -> list[EvidenceItem]:
    """Move one best accepted item per coverage slot forward without changing the list size."""
    accepted = [deepcopy(item) for item in items if item.get("status") == "accepted"]
    remainder = [deepcopy(item) for item in items if item.get("status") != "accepted"]
    selected: list[EvidenceItem] = []
    selected_indexes: set[int] = set()
    for topic, source_suffixes, preferred_terms in coverage:
        candidates: list[tuple[int, int, EvidenceItem]] = []
        for index, item in enumerate(accepted):
            if index in selected_indexes:
                continue
            source = normalize_source(item.get("source", ""))
            if not any(source == suffix or source.endswith("/" + suffix) for suffix in source_suffixes):
                continue
            searchable = normalize_content(item.get("content", ""))
            term_hits = sum(normalize_content(term) in searchable for term in preferred_terms)
            candidates.append((term_hits, -index, item))
        if not candidates:
            continue
        best = max(candidates, key=lambda value: value[:2])
        chosen_index = -best[1]
        chosen = best[2]
        metadata = dict(chosen.get("metadata", {}))
        metadata["coverage_topic"] = topic
        chosen["metadata"] = metadata
        selected.append(chosen)
        selected_indexes.add(chosen_index)
    ordered = [*selected, *(item for index, item in enumerate(accepted) if index not in selected_indexes), *remainder]
    for index, item in enumerate(ordered, start=1):
        item["citation_id"] = f"E{index}"
    return ordered
