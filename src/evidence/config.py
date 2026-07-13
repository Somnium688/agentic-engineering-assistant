from dataclasses import dataclass
from src.core.config import (DEFAULT_EVIDENCE_LOCAL_KB_MIN_TOKEN_MATCHES,
                             DEFAULT_EVIDENCE_TOP_K, DEFAULT_EVIDENCE_VECTOR_MIN_RELEVANCE)


@dataclass(frozen=True)
class EvidenceFilterConfig:
    """Central defaults for deterministic evidence acceptance (not experimentally tuned)."""

    vector_min_relevance: float = DEFAULT_EVIDENCE_VECTOR_MIN_RELEVANCE
    local_kb_min_token_matches: int = DEFAULT_EVIDENCE_LOCAL_KB_MIN_TOKEN_MATCHES


DEFAULT_EVIDENCE_FILTER_CONFIG = EvidenceFilterConfig()


@dataclass(frozen=True)
class EvidenceRankingConfig:
    """Central deterministic ranking weights; defaults are engineering heuristics."""

    project_base: float = 160.0
    local_kb_base: float = 200.0
    vector_kb_base: float = 100.0
    user_base: float = 80.0
    direct_project_bonus: float = 160.0
    explicit_entity_bonus: float = 100.0
    relevance_weight: float = 40.0
    locator_bonus: float = 15.0
    nonempty_content_bonus: float = 10.0
    cross_source_bonus: float = 20.0
    prompt_top_k: int = DEFAULT_EVIDENCE_TOP_K
    direct_project_tools: tuple[str, ...] = ("read_text_file", "search_code_files")


DEFAULT_EVIDENCE_RANKING_CONFIG = EvidenceRankingConfig()
