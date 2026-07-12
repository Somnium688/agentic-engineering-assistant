from src.evidence.validation import validate_answer_evidence
from src.graph.v2_nodes import generate_answer_v2


def _evidence(citation_id: str, *, status="accepted", source="docs/a.md",
              content="confirmed configuration", tool_name="read_text_file") -> dict:
    return {
        "evidence_id": citation_id, "citation_id": citation_id, "source_type": "project",
        "source": source, "locator": "line:1", "content": content, "relevance": None,
        "status": status, "supports": [], "metadata": {"tool_name": tool_name},
    }


def test_valid_answer_citations_pass() -> None:
    answer = "## 已确认事实\n- 配置存在 [E1]\n\n## 可能原因\n可能是环境差异。\n\n## 证据来源\n- [E1] docs/a.md"
    result = validate_answer_evidence(final_answer=answer, evidence=[_evidence("E1")])
    assert result["valid"] is True
    assert result["cited_ids"] == ["E1"]


def test_missing_citation_fails() -> None:
    result = validate_answer_evidence(final_answer="fact [E2]", evidence=[_evidence("E1")])
    assert "citation_not_found:E2" in result["errors"]


def test_rejected_citation_fails() -> None:
    result = validate_answer_evidence(final_answer="fact [E1]", evidence=[_evidence("E1", status="rejected")])
    assert "citation_not_accepted:E1" in result["errors"]


def test_rejected_evidence_in_prompt_fails() -> None:
    rejected = _evidence("E1", status="rejected", content="rejected secret fragment")
    result = validate_answer_evidence(final_answer="safe answer", evidence=[rejected],
                                      prompt="context: rejected secret fragment")
    assert "rejected_evidence_in_prompt:E1" in result["errors"]


def test_duplicate_citation_id_fails() -> None:
    result = validate_answer_evidence(final_answer="fact [E1]", evidence=[_evidence("E1"), _evidence("E1")])
    assert "duplicate_citation_id:E1" in result["errors"]


def test_top_k_outside_citation_fails() -> None:
    evidence = [_evidence("E1"), _evidence("E2", source="docs/b.md")]
    result = validate_answer_evidence(final_answer="fact [E2]", evidence=evidence, top_k=1)
    assert "citation_outside_prompt_top_k:E2" in result["errors"]


def test_strong_conclusion_without_accepted_evidence_fails() -> None:
    result = validate_answer_evidence(final_answer="可以确定根因是配置错误。", evidence=[])
    assert "strong_conclusion_without_accepted_evidence" in result["errors"]


def test_directory_scan_cannot_prove_explicit_file() -> None:
    scan = _evidence("E1", source="scan_project_tree", tool_name="scan_project_tree")
    result = validate_answer_evidence(final_answer="config.yaml exists [E1]", evidence=[scan],
                                      explicit_file_entities=["config.yaml"])
    assert "explicit_file_supported_by_directory_scan:config.yaml:E1" in result["errors"]


def test_rule_fallback_answer_has_valid_citations(monkeypatch) -> None:
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "LLM_ERROR: offline")
    state = {"user_question": "test", "fault_category": "general", "evidence": [_evidence("E1")],
             "evidence_top_k": 8, "context_enough": True, "confidence": 0.8,
             "missing_information": [], "investigation_plan": []}
    answer = generate_answer_v2(state)["final_answer"]
    result = validate_answer_evidence(final_answer=answer, evidence=state["evidence"], top_k=8)
    assert result["valid"] is True


def test_rule_fallback_without_evidence_avoids_confirmed_facts(monkeypatch) -> None:
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "LLM_ERROR: offline")
    state = {"user_question": "missing file", "fault_category": "general", "evidence": [],
             "evidence_top_k": 8, "context_enough": False, "confidence": 0.15,
             "missing_information": ["config.yaml"], "investigation_plan": []}
    answer = generate_answer_v2(state)["final_answer"]
    result = validate_answer_evidence(final_answer=answer, evidence=[], top_k=8)
    assert "## 已确认事实" not in answer
    assert result["valid"] is True


def test_validation_result_structure_is_stable() -> None:
    result = validate_answer_evidence(final_answer="", evidence=[_evidence("E1")])
    assert list(result) == ["valid", "errors", "warnings", "cited_ids", "accepted_ids",
                            "rejected_ids", "uncited_accepted_ids"]
    assert result["uncited_accepted_ids"] == ["E1"]
