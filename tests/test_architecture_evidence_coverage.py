import re

from src.agent.service import run_diagnosis
from src.evidence.ranking import accepted_evidence_for_prompt, prioritize_evidence_coverage
from src.evidence.validation import validate_answer_evidence


QUESTION = "解释当前项目的 V2 工作流、Evidence pipeline 和 SQLite 会话恢复分别由哪些模块负责"


def _evidence(index: int, source: str, content: str) -> dict:
    return {
        "evidence_id": f"id-{index}", "citation_id": f"E{index}", "source_type": "project",
        "source": source, "locator": f"lines:{index}-{index + 1}", "content": content,
        "relevance": None, "status": "accepted", "supports": ["代码结构解释"],
        "metadata": {"rank_score": 150.0},
    }


def test_coverage_reorders_topics_without_increasing_top_k() -> None:
    ranked = [
        *[_evidence(index, "src/graph/workflow.py", f"workflow fragment {index}") for index in range(1, 9)],
        _evidence(9, "docs/evidence_pipeline.md", "normalize filter rank evidence"),
        _evidence(10, "src/storage/session_store.py", "save_session_state load_session_state"),
    ]
    covered = prioritize_evidence_coverage(ranked, [
        ("workflow", ("src/graph/workflow.py",), ("workflow",)),
        ("evidence_pipeline", ("docs/evidence_pipeline.md",), ("normalize", "filter")),
        ("sqlite_checkpoint", ("src/storage/session_store.py",), ("save_session_state",)),
    ])
    selected = accepted_evidence_for_prompt(covered, top_k=8)

    assert len(selected) == 8
    assert {item["metadata"].get("coverage_topic") for item in selected} >= {
        "workflow", "evidence_pipeline", "sqlite_checkpoint",
    }
    assert {item["source"] for item in selected} >= {
        "src/graph/workflow.py", "docs/evidence_pipeline.md", "src/storage/session_store.py",
    }


def test_composite_architecture_answer_covers_every_responsibility_with_valid_citations(monkeypatch) -> None:
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "LLM_ERROR: deterministic test")
    result = run_diagnosis(QUESTION)
    selected = accepted_evidence_for_prompt(result["evidence"], top_k=result["evidence_top_k"])
    selected_sources = {item["source"] for item in selected}

    assert result["evidence_top_k"] == 8
    assert {
        "src/graph/workflow.py", "docs/evidence_pipeline.md", "src/storage/session_store.py",
        "src/agent/service.py", "src/models/session.py", "streamlit_app.py",
    } <= selected_sources

    answer = result["final_answer"]
    expected_claims = (
        "src/storage/session_store.py", "SQLite checkpoint CRUD",
        "src/agent/service.py", "resume_diagnosis",
        "src/models/session.py", "跨轮 State 合并",
        "streamlit_app.py", "页面恢复入口",
    )
    assert all(claim in answer for claim in expected_claims)

    sections = {
        "workflow": r"V2 工作流：[^\n]*\[(E\d+)\]",
        "evidence": r"Evidence pipeline：[^\n]*\[(E\d+)\]",
        "session": r"SQLite checkpoint CRUD：[^\n]*\[(E\d+)\]",
    }
    cited = {topic: re.search(pattern, answer) for topic, pattern in sections.items()}
    assert all(match is not None for match in cited.values())
    accepted_ids = {item["citation_id"] for item in selected}
    assert {match.group(1) for match in cited.values() if match} <= accepted_ids

    validation = validate_answer_evidence(
        final_answer=answer, evidence=result["evidence"], top_k=result["evidence_top_k"],
        explicit_file_entities=result.get("key_entities", []),
    )
    assert validation["valid"] is True

