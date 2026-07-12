from copy import deepcopy

from src.evidence import normalize_and_deduplicate_evidence
from src.graph.v2_nodes import generate_answer_v2


def _evidence(source: str, content: str, *, locator: str | None = None,
              source_type: str = "project", supports=None, metadata=None, relevance=None) -> dict:
    return {
        "evidence_id": f"id-{source}-{locator}", "citation_id": "", "source_type": source_type,
        "source": source, "locator": locator, "content": content, "relevance": relevance,
        "status": "unreviewed", "supports": supports or [], "metadata": metadata or {},
    }


def test_exact_duplicates_are_collapsed() -> None:
    result = normalize_and_deduplicate_evidence([
        _evidence("docs/a.md", "same evidence"),
        _evidence("./DOCS\\a.md", " same   evidence "),
    ])
    assert len(result) == 1


def test_same_source_and_locator_keep_more_complete_item() -> None:
    result = normalize_and_deduplicate_evidence([
        _evidence("docs/a.md", "short", locator="line:8"),
        _evidence("DOCS/a.md", "a more complete evidence fragment", locator=" LINE:8 "),
    ])
    assert len(result) == 1
    assert result[0]["content"] == "a more complete evidence fragment"


def test_local_and_vector_duplicate_content_merge_backend_information() -> None:
    result = normalize_and_deduplicate_evidence([
        _evidence("kb/local.md", "Install python-dotenv before startup.", source_type="local_kb",
                  metadata={"backend": "keyword"}),
        _evidence("vector/guide.md", "Install python-dotenv before startup.", source_type="vector_kb",
                  metadata={"backend": "chroma", "raw_score": 0.2}),
    ])
    assert len(result) == 1
    assert result[0]["metadata"]["source_types"] == ["vector_kb", "local_kb"]
    assert result[0]["metadata"]["backends"] == ["chroma", "keyword"]
    assert set(result[0]["metadata"]["merged_sources"]) == {"kb/local.md", "vector/guide.md"}


def test_same_text_from_different_sources_is_not_all_deleted() -> None:
    result = normalize_and_deduplicate_evidence([
        _evidence("docs/a.md", "independently repeated fact"),
        _evidence("docs/b.md", "independently repeated fact"),
    ])
    assert len(result) == 1
    assert set(result[0]["metadata"]["merged_sources"]) == {"docs/a.md", "docs/b.md"}


def test_overlapping_fragments_merge_metadata_and_supports() -> None:
    base = "The application requires an API key configured in the environment before startup."
    result = normalize_and_deduplicate_evidence([
        _evidence("docs/a.md", base, supports=["startup"], metadata={"page": 2}),
        _evidence("./docs/a.md", base + " Verify it first.", supports=["env", "startup"],
                  metadata={"topic": "configuration"}),
    ])
    assert len(result) == 1
    assert result[0]["supports"] == ["startup", "env"]
    assert result[0]["metadata"]["page"] == 2
    assert result[0]["metadata"]["topic"] == "configuration"


def test_citation_numbers_are_stable_for_same_input_order() -> None:
    inputs = [_evidence("a.md", "alpha unique content"), _evidence("b.md", "beta unique content")]
    first = normalize_and_deduplicate_evidence(deepcopy(inputs))
    second = normalize_and_deduplicate_evidence(deepcopy(inputs))
    assert [item["citation_id"] for item in first] == ["E1", "E2"]
    assert [item["citation_id"] for item in second] == ["E1", "E2"]
    assert inputs[0]["citation_id"] == ""


def test_final_answer_prefers_stable_citation_id(monkeypatch) -> None:
    item = _evidence("docs/a.md", "confirmed fact")
    item["citation_id"] = "E1"
    item["status"] = "accepted"
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "LLM_ERROR: offline")
    result = generate_answer_v2({
        "user_question": "test", "fault_category": "general", "evidence": [item],
        "context_enough": True, "confidence": 0.8, "investigation_plan": [],
        "missing_information": [],
    })
    assert "[E1] docs/a.md" in result["final_answer"]
