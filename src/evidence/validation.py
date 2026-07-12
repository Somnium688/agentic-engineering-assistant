import re
from typing import Any, TypedDict

from src.evidence.config import DEFAULT_EVIDENCE_RANKING_CONFIG
from src.evidence.normalization import normalize_content, normalize_source
from src.models.diagnosis import EvidenceItem


class ValidationResult(TypedDict):
    valid: bool
    errors: list[str]
    warnings: list[str]
    cited_ids: list[str]
    accepted_ids: list[str]
    rejected_ids: list[str]
    uncited_accepted_ids: list[str]


_CITATION = re.compile(r"\[(E\d+)\]")
_E_LIKE = re.compile(r"\[(E[^\]]*)\]")
_STRONG_WITHOUT_EVIDENCE = (
    "已确认根因", "可以确定", "可以确认",
    "confirmed root cause", "we can determine", "it is certain",
)
_UNCERTAINTY = ("可能", "待确认", "尚需", "仍需", "或许", "推测", "may", "might", "could", "possibly", "unconfirmed")
_INVALID_SOURCES = {"", "unknown", "unknown source", "未知来源"}


def _ordered_unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _section(answer: str, names: tuple[str, ...]) -> str:
    headings = list(re.finditer(r"^#{1,6}\s+(.+?)\s*$", answer, re.M))
    for index, heading in enumerate(headings):
        if any(name.casefold() in heading.group(1).casefold() for name in names):
            end = headings[index + 1].start() if index + 1 < len(headings) else len(answer)
            return answer[heading.end():end].strip()
    return ""


def _source_matches(item: EvidenceItem, entity: str) -> bool:
    sources = [item.get("source", ""), *item.get("metadata", {}).get("merged_sources", [])]
    target = normalize_source(entity)
    return any(
        normalize_source(str(source)) == target or normalize_source(str(source)).endswith("/" + target)
        for source in sources
    )


def validate_answer_evidence(
    *,
    final_answer: str,
    evidence: list[EvidenceItem],
    prompt: str | None = None,
    top_k: int | None = None,
    explicit_file_entities: list[str] | None = None,
) -> ValidationResult:
    """Deterministically validate citations without changing production output."""
    errors: list[str] = []
    warnings: list[str] = []
    ids = [str(item.get("citation_id", "")) for item in evidence]
    accepted_ids = [str(item.get("citation_id")) for item in evidence if item.get("status") == "accepted"]
    rejected_ids = [str(item.get("citation_id")) for item in evidence if item.get("status") == "rejected"]
    cited_ids = _ordered_unique(_CITATION.findall(final_answer))

    duplicates = _ordered_unique(value for value in ids if value and ids.count(value) > 1)
    if duplicates:
        errors.append(f"duplicate_citation_id:{','.join(duplicates)}")
    expected_order = [f"E{index}" for index in range(1, len(evidence) + 1)]
    if ids != expected_order:
        errors.append("citation_order_mismatch")

    by_id = {str(item.get("citation_id")): item for item in evidence}
    malformed = [value for value in _E_LIKE.findall(final_answer) if not re.fullmatch(r"E\d+", value)]
    if malformed:
        errors.append(f"unparseable_citation:{','.join(_ordered_unique(malformed))}")
    for citation in cited_ids:
        item = by_id.get(citation)
        if item is None:
            errors.append(f"citation_not_found:{citation}")
            continue
        if item.get("status") != "accepted":
            errors.append(f"citation_not_accepted:{citation}")
        if not normalize_content(item.get("content", "")):
            errors.append(f"cited_evidence_empty:{citation}")
        if normalize_source(item.get("source", "")) in _INVALID_SOURCES:
            errors.append(f"cited_evidence_invalid_source:{citation}")

    limit = DEFAULT_EVIDENCE_RANKING_CONFIG.prompt_top_k if top_k is None else max(0, top_k)
    prompt_allowed = set(accepted_ids[:limit])
    for citation in cited_ids:
        if citation in accepted_ids and citation not in prompt_allowed:
            errors.append(f"citation_outside_prompt_top_k:{citation}")

    for item in evidence:
        if item.get("status") != "rejected":
            continue
        content = normalize_content(item.get("content", ""))
        if content and content in normalize_content(final_answer):
            errors.append(f"rejected_evidence_in_final_answer:{item.get('citation_id')}")
        if prompt is not None and content and content in normalize_content(prompt):
            errors.append(f"rejected_evidence_in_prompt:{item.get('citation_id')}")

    if not accepted_ids and any(term.casefold() in final_answer.casefold() for term in _STRONG_WITHOUT_EVIDENCE):
        errors.append("strong_conclusion_without_accepted_evidence")

    confirmed = _section(final_answer, ("已确认事实", "confirmed facts"))
    if confirmed:
        confirmed_ids = _CITATION.findall(confirmed)
        if not confirmed_ids or not any(value in prompt_allowed for value in confirmed_ids):
            errors.append("confirmed_facts_missing_valid_citation")
    possible = _section(final_answer, ("可能原因", "possible causes"))
    if possible and not _CITATION.search(possible):
        if not any(term.casefold() in possible.casefold() for term in _UNCERTAINTY):
            errors.append("possible_causes_missing_uncertainty")
    sources_section = _section(final_answer, ("证据来源", "evidence sources"))
    if sources_section:
        source_ids = _CITATION.findall(sources_section)
        if any(value not in by_id for value in source_ids):
            errors.append("evidence_sources_contains_unresolvable_citation")

    for entity in explicit_file_entities or []:
        matching = {citation for citation, item in by_id.items() if _source_matches(item, entity)}
        for citation in cited_ids:
            item = by_id.get(citation)
            if not item or item.get("source_type") != "project" or citation in matching:
                continue
            if item.get("metadata", {}).get("tool_name") == "scan_project_tree" or item.get("source") == "scan_project_tree":
                errors.append(f"explicit_file_supported_by_directory_scan:{entity}:{citation}")

    uncited = [value for value in accepted_ids if value not in cited_ids]
    if uncited:
        warnings.append(f"uncited_accepted_evidence:{','.join(uncited)}")
    return {
        "valid": not errors,
        "errors": _ordered_unique(errors),
        "warnings": warnings,
        "cited_ids": cited_ids,
        "accepted_ids": accepted_ids,
        "rejected_ids": rejected_ids,
        "uncited_accepted_ids": uncited,
    }
