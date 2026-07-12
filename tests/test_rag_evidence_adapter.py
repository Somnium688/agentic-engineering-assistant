import pytest

from src.retrieval import rag_result_to_evidence


def _result(tool_name: str, status: str, content: str, error=None) -> dict:
    return {
        "tool_name": tool_name, "parameters": {}, "status": status, "content": content,
        "matched_sources": [], "error": error, "started_at": "", "finished_at": "", "duration_ms": 0.0,
    }


def test_local_keyword_hits_become_individual_evidence_items() -> None:
    result = _result("search_knowledge_base", "success", "header\ndata/knowledge_base/a.md:12: First hit\ndata/knowledge_base/a.md:19: Second hit")
    evidence = rag_result_to_evidence(result, ["dependency"])
    assert [(item["source"], item["locator"], item["content"]) for item in evidence] == [
        ("data/knowledge_base/a.md", "line:12", "First hit"),
        ("data/knowledge_base/a.md", "line:19", "Second hit"),
    ]
    assert all(item["relevance"] is None and item["metadata"]["backend"] == "keyword" for item in evidence)


def test_chroma_hits_preserve_metadata_and_normalize_distance() -> None:
    content = """diagnostics
result

document 1
source: docs/guide.md
score: 0.25
metadata: {'source': 'docs/guide.md', 'page': 3, 'topic': 'startup'}
document fragment:
Run the application.

---

document 2
source: docs/env.md
score: 1.0
metadata: {'chunk_id': 'env-2'}
document fragment:
Set the API key."""
    evidence = rag_result_to_evidence(_result("search_vector_knowledge_base", "success", content))
    assert len(evidence) == 2
    assert evidence[0]["source"] == "docs/guide.md"
    assert evidence[0]["locator"] == "page:3"
    assert evidence[0]["relevance"] == pytest.approx(0.8)
    assert evidence[0]["metadata"]["raw_score"] == 0.25
    assert evidence[1]["locator"] == "chunk_id:env-2"
    assert evidence[1]["relevance"] == pytest.approx(0.5)


@pytest.mark.parametrize("status", ["empty", "failed", "skipped"])
def test_non_success_rag_results_never_become_evidence(status: str) -> None:
    error = {"error_type": "tool_error", "message": "boom", "recoverable": True,
             "source": "test", "details": {}} if status == "failed" else None
    result = _result("search_knowledge_base", status, "data/knowledge_base/a.md:1: misleading", error)
    assert rag_result_to_evidence(result) == []
