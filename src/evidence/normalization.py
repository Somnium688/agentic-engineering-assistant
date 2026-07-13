import re
from copy import deepcopy
from difflib import SequenceMatcher
from typing import Any

from src.models.diagnosis import EvidenceItem


def _ordered_unique(values: list[Any]) -> list[Any]:
    result: list[Any] = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def normalize_source(source: str) -> str:
    """Create a comparison form without discarding the original display value."""
    normalized = source.strip().replace("\\", "/")
    normalized = re.sub(r"/+", "/", normalized)
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized.rstrip("/").casefold()


def normalize_locator(locator: str | None) -> str:
    if locator is None:
        return ""
    return re.sub(r"\s+", "", str(locator)).casefold()


def normalize_content(content: str) -> str:
    return " ".join(content.split()).casefold()


def _highly_overlapping(left: str, right: str) -> bool:
    if not left or not right:
        return False
    shorter, longer = sorted((left, right), key=len)
    if len(shorter) < 24:
        return False
    if shorter in longer and len(shorter) / len(longer) >= 0.8:
        return True
    return SequenceMatcher(None, left, right, autojunk=False).ratio() >= 0.88


def _duplicates(left: EvidenceItem, right: EvidenceItem) -> bool:
    left_source, right_source = normalize_source(left["source"]), normalize_source(right["source"])
    left_locator, right_locator = normalize_locator(left.get("locator")), normalize_locator(right.get("locator"))
    left_content, right_content = normalize_content(left["content"]), normalize_content(right["content"])
    atomic_project_fragment = (
        left.get("metadata", {}).get("atomic_project_fragment") is True
        or right.get("metadata", {}).get("atomic_project_fragment") is True
    )
    if atomic_project_fragment and left_source != right_source:
        return False
    if left_content and left_content == right_content:
        return True
    if left_source and left_source == right_source:
        if left_locator and left_locator == right_locator:
            return True
        return _highly_overlapping(left_content, right_content)
    return False


def _completeness(item: EvidenceItem) -> tuple[int, int, int, int]:
    metadata = item.get("metadata", {})
    meaningful_metadata = sum(value not in (None, "", [], {}) for value in metadata.values())
    return (
        len(normalize_content(item.get("content", ""))),
        int(bool(item.get("locator"))),
        meaningful_metadata,
        int(item.get("relevance") is not None),
    )


def _merge_metadata(primary: dict[str, Any], secondary: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(primary)
    for key, value in secondary.items():
        if key not in merged or merged[key] in (None, "", [], {}):
            merged[key] = deepcopy(value)
        elif merged[key] != value:
            values = merged[key] if isinstance(merged[key], list) else [merged[key]]
            incoming = value if isinstance(value, list) else [value]
            merged[key] = _ordered_unique([*values, *incoming])
    return merged


def _merge(left: EvidenceItem, right: EvidenceItem) -> EvidenceItem:
    # Ties keep the earlier item, making the result deterministic for a fixed order.
    primary, secondary = (right, left) if _completeness(right) > _completeness(left) else (left, right)
    merged: EvidenceItem = deepcopy(primary)
    merged["supports"] = _ordered_unique([*left.get("supports", []), *right.get("supports", [])])
    merged["metadata"] = _merge_metadata(primary.get("metadata", {}), secondary.get("metadata", {}))

    sources = _ordered_unique([
        *primary.get("metadata", {}).get("merged_sources", []), primary["source"],
        *secondary.get("metadata", {}).get("merged_sources", []), secondary["source"],
    ])
    source_types = _ordered_unique([
        *primary.get("metadata", {}).get("source_types", []), primary["source_type"],
        *secondary.get("metadata", {}).get("source_types", []), secondary["source_type"],
    ])
    backends = _ordered_unique([
        *primary.get("metadata", {}).get("backends", []), primary.get("metadata", {}).get("backend"),
        *secondary.get("metadata", {}).get("backends", []), secondary.get("metadata", {}).get("backend"),
    ])
    merged["metadata"]["merged_sources"] = [value for value in sources if value]
    merged["metadata"]["source_types"] = [value for value in source_types if value]
    merged["metadata"]["backends"] = [value for value in backends if value]
    return merged


def normalize_and_deduplicate_evidence(items: list[EvidenceItem]) -> list[EvidenceItem]:
    """Deduplicate evidence and assign stable display citations in retained-group order."""
    retained: list[EvidenceItem] = []
    for original in items:
        item = deepcopy(original)
        for index, existing in enumerate(retained):
            if _duplicates(existing, item):
                retained[index] = _merge(existing, item)
                break
        else:
            retained.append(item)
    for index, item in enumerate(retained, start=1):
        item["citation_id"] = f"E{index}"
    return retained
