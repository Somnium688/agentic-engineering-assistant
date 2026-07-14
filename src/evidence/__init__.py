"""Evidence normalization and consolidation."""

from src.evidence.normalization import normalize_and_deduplicate_evidence
from src.evidence.filtering import filter_evidence
from src.evidence.ranking import accepted_evidence_for_prompt, prioritize_evidence_coverage, rank_evidence
from src.evidence.validation import validate_answer_evidence

__all__ = [
    "accepted_evidence_for_prompt", "prioritize_evidence_coverage", "filter_evidence",
    "normalize_and_deduplicate_evidence", "rank_evidence", "validate_answer_evidence",
]
