from copy import deepcopy

from src.evidence.config import EvidenceRankingConfig
from src.evidence.ranking import accepted_evidence_for_prompt, rank_evidence
from src.graph.v2_nodes import generate_answer_v2


def _evidence(source_type: str, source: str, *, status="accepted", relevance=None,
              locator=None, metadata=None, content="useful evidence") -> dict:
    return {
        "evidence_id": source, "citation_id": "", "source_type": source_type,
        "source": source, "locator": locator, "content": content, "relevance": relevance,
        "status": status, "supports": [], "metadata": metadata or {},
    }


def test_direct_project_evidence_precedes_weak_vector() -> None:
    ranked = rank_evidence([
        _evidence("vector_kb", "vector.md", relevance=0.51),
        _evidence("project", "src/main.py", metadata={"tool_name": "read_text_file"}),
    ])
    assert [item["source"] for item in ranked] == ["src/main.py", "vector.md"]


def test_explicit_file_match_gets_priority() -> None:
    ranked = rank_evidence([
        _evidence("project", "README.md"),
        _evidence("project", "config.yaml"),
    ], explicit_file_entities=["config.yaml"])
    assert ranked[0]["source"] == "config.yaml"
    assert ranked[0]["metadata"]["rank_factors"]["explicit_entity_match"] is True


def test_vector_relevance_orders_high_before_low() -> None:
    ranked = rank_evidence([
        _evidence("vector_kb", "low.md", relevance=0.55),
        _evidence("vector_kb", "high.md", relevance=0.9),
    ])
    assert [item["source"] for item in ranked] == ["high.md", "low.md"]


def test_cross_source_support_receives_bonus() -> None:
    ranked = rank_evidence([
        _evidence("local_kb", "single.md"),
        _evidence("local_kb", "merged.md", metadata={
            "merged_sources": ["merged.md", "vector.md"], "backends": ["keyword", "chroma"],
        }),
    ])
    assert ranked[0]["source"] == "merged.md"
    assert ranked[0]["metadata"]["cross_source_support_count"] == 2
    assert ranked[0]["metadata"]["rank_score"] > ranked[1]["metadata"]["rank_score"]


def test_rejected_evidence_is_retained_after_accepted() -> None:
    rejected = _evidence("project", "rejected.md", status="rejected", relevance=1.0,
                         metadata={"rejection_reasons": ["invalid_source"]})
    ranked = rank_evidence([rejected, _evidence("vector_kb", "accepted.md", relevance=0.5)])
    assert [item["status"] for item in ranked] == ["accepted", "rejected"]
    assert ranked[1]["metadata"]["rejection_reasons"] == ["invalid_source"]


def test_same_input_has_stable_order_and_post_rank_citations() -> None:
    inputs = [_evidence("vector_kb", "b.md", relevance=0.8), _evidence("project", "a.md")]
    first = rank_evidence(deepcopy(inputs)); second = rank_evidence(deepcopy(inputs))
    assert [(item["source"], item["citation_id"]) for item in first] == [
        (item["source"], item["citation_id"]) for item in second
    ]
    assert [item["citation_id"] for item in first] == ["E1", "E2"]


def test_prompt_uses_only_ranked_accepted_top_k(monkeypatch) -> None:
    captured = {}
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: captured.setdefault("prompt", prompt) or "answer")
    ranked = rank_evidence([
        _evidence("vector_kb", "second.md", relevance=0.6, content="SECOND_CONTENT"),
        _evidence("vector_kb", "first.md", relevance=0.9, content="FIRST_CONTENT"),
        _evidence("project", "rejected.md", status="rejected", content="REJECTED_CONTENT"),
    ])
    generate_answer_v2({"user_question": "test", "fault_category": "general", "evidence": ranked,
                        "evidence_top_k": 1, "context_enough": True, "confidence": 0.8,
                        "missing_information": [], "investigation_plan": []})
    assert "FIRST_CONTENT" in captured["prompt"]
    assert "SECOND_CONTENT" not in captured["prompt"]
    assert "REJECTED_CONTENT" not in captured["prompt"]


def test_prompt_top_k_is_configurable() -> None:
    items = [_evidence("project", f"{index}.md") for index in range(4)]
    assert len(accepted_evidence_for_prompt(items)) == 4
    assert len(accepted_evidence_for_prompt(items, config=EvidenceRankingConfig(prompt_top_k=2))) == 2
