from src.evidence.config import EvidenceFilterConfig
from src.evidence.filtering import filter_evidence
from src.graph.v2_nodes import evaluate_evidence, generate_answer_v2


def _evidence(source_type: str, *, source: str = "docs/a.md", content: str = "API key setup",
              relevance=None, metadata=None) -> dict:
    return {
        "evidence_id": "id", "citation_id": "E1", "source_type": source_type,
        "source": source, "locator": None, "content": content, "relevance": relevance,
        "status": "unreviewed", "supports": [], "metadata": metadata or {},
    }


def test_high_relevance_vector_evidence_is_accepted() -> None:
    result = filter_evidence([_evidence("vector_kb", relevance=0.8)], query="API key")
    assert result[0]["status"] == "accepted"


def test_low_relevance_vector_evidence_is_rejected_with_reason() -> None:
    result = filter_evidence([_evidence("vector_kb", relevance=0.2)], query="API key")
    assert result[0]["status"] == "rejected"
    assert "below_relevance_threshold" in result[0]["metadata"]["rejection_reasons"]


def test_local_kb_without_relevance_uses_query_tokens() -> None:
    accepted = filter_evidence([_evidence("local_kb", content="Configure the API key")], query="API key failure")
    rejected = filter_evidence([_evidence("local_kb", content="Docker startup")], query="API key failure")
    assert accepted[0]["status"] == "accepted"
    assert rejected[0]["status"] == "rejected"
    assert "query_token_not_matched" in rejected[0]["metadata"]["rejection_reasons"]


def test_empty_content_is_rejected() -> None:
    result = filter_evidence([_evidence("project", content="   ")], query="anything")
    assert result[0]["status"] == "rejected"
    assert "empty_content" in result[0]["metadata"]["rejection_reasons"]


def test_explicit_file_not_matched_cannot_make_context_enough() -> None:
    state = {
        "user_question": "What is in config.yaml?", "normalized_question": "What is in config.yaml?",
        "fault_category": "项目结构解释", "key_entities": ["config.yaml"],
        "evidence": [_evidence("project", source="scan_project_tree", content="src/main.py\nREADME.md")],
        "missing_information": [], "errors": [], "matched_files": ["README.md"],
    }
    result = evaluate_evidence(state)
    assert result["context_enough"] is False
    assert result["evidence"][0]["status"] == "rejected"
    assert "explicit_entity_not_matched" in result["evidence"][0]["metadata"]["rejection_reasons"]


def test_rejected_evidence_is_not_sent_to_final_prompt(monkeypatch) -> None:
    captured = {}
    def fake_llm(prompt: str) -> str:
        captured["prompt"] = prompt
        return "answer"
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", fake_llm)
    rejected = _evidence("vector_kb", content="DO_NOT_INCLUDE", relevance=0.1)
    rejected["status"] = "rejected"
    accepted = _evidence("project", source="README.md", content="VISIBLE")
    accepted["status"] = "accepted"
    generate_answer_v2({"user_question": "test", "fault_category": "general", "evidence": [rejected, accepted],
                        "context_enough": True, "confidence": 0.8, "missing_information": [], "investigation_plan": []})
    assert "VISIBLE" in captured["prompt"]
    assert "DO_NOT_INCLUDE" not in captured["prompt"]


def test_vector_threshold_is_configurable() -> None:
    item = _evidence("vector_kb", relevance=0.6)
    accepted = filter_evidence([item], query="test", config=EvidenceFilterConfig(vector_min_relevance=0.5))
    rejected = filter_evidence([item], query="test", config=EvidenceFilterConfig(vector_min_relevance=0.7))
    assert accepted[0]["status"] == "accepted"
    assert rejected[0]["status"] == "rejected"


def test_merged_local_provenance_can_validate_low_vector_score() -> None:
    item = _evidence("vector_kb", relevance=0.2, content="Configure the API key",
                     metadata={"source_types": ["vector_kb", "local_kb"],
                               "merged_sources": ["docs/vector.md", "kb/api.md"]})
    result = filter_evidence([item], query="API key failure")
    assert result[0]["status"] == "accepted"
    assert result[0]["metadata"]["rejection_reasons"] == []
