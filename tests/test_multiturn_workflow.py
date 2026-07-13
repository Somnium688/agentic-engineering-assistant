from copy import deepcopy

import pytest

from src.agent.service import build_initial_state, run_diagnosis
from src.evidence import filter_evidence, normalize_and_deduplicate_evidence, rank_evidence
from src.evidence.validation import validate_answer_evidence
from src.graph.v2_nodes import check_information, classify_fault, normalize_request
from src.models.session import append_assistant_turn, merge_user_turn


def _project_evidence(source: str, content: str, *, status="accepted") -> dict:
    return {
        "evidence_id": source, "citation_id": "E9", "source_type": "project", "source": source,
        "locator": "line:1", "content": content, "relevance": None, "status": status,
        "supports": [], "metadata": {"tool_name": "read_text_file", "rejection_reasons": [],
                                      **({"tool_failed": True} if status == "rejected" else {})},
    }


class FakeMultiturnWorkflow:
    def __init__(self) -> None:
        self.inputs = []

    def invoke(self, state: dict) -> dict:
        self.inputs.append(deepcopy(state))
        if state["current_user_input"] == "broken":
            return {
                **state, "needs_clarification": True, "context_enough": False,
                "missing_information": ["runtime details"],
                "clarification_question": "Which runtime and exact error?",
                "final_answer": "Please provide runtime and exact error.",
            }
        evidence = [*state.get("evidence", []), _project_evidence("src/main.py", "entry point fact")]
        evidence = normalize_and_deduplicate_evidence(evidence)
        evidence = filter_evidence(evidence, query=state["current_user_input"])
        evidence = rank_evidence(evidence)
        accepted = [item for item in evidence if item["status"] == "accepted"]
        citation = accepted[0]["citation_id"]
        return {
            **state, "evidence": evidence, "needs_clarification": False, "context_enough": True,
            "missing_information": [], "clarification_question": "",
            "final_answer": f"## 已确认事实\n- entry point [{citation}]\n\n## 可能原因\n可能是运行环境差异。\n\n## 证据来源\n- [{citation}] src/main.py",
        }


@pytest.fixture()
def fake_workflow(monkeypatch):
    workflow = FakeMultiturnWorkflow()
    monkeypatch.setattr("src.agent.service.get_compiled_workflow", lambda version="v2": workflow)
    return workflow


def test_legacy_single_turn_call_is_compatible(fake_workflow) -> None:
    result = run_diagnosis("single question", session_id="single")
    assert result["session_id"] == "single"
    assert result["turn_index"] == 1
    assert [message["role"] for message in result["messages"]] == ["user", "assistant"]


def test_pending_question_answer_continues_same_session(fake_workflow) -> None:
    first = run_diagnosis("broken", session_id="session-one")
    assert first["awaiting_user_input"] is True
    assert first["pending_question"] == "Which runtime and exact error?"
    second = run_diagnosis("Python 3.11 on Windows: ModuleNotFoundError dotenv", previous_state=first)
    assert second["session_id"] == first["session_id"]
    assert second["turn_index"] == 2
    assert second["previous_run_id"] == first["run_id"]
    assert second["awaiting_user_input"] is False
    assert second["pending_question"] == ""
    assert second["needs_clarification"] is False
    assert second["confirmed_facts"][-1] == "Python 3.11 on Windows: ModuleNotFoundError dotenv"
    assert any(item["source_type"] == "user" for item in second["evidence"])


def test_previous_evidence_is_retained_and_recited_after_ranking(fake_workflow) -> None:
    first = run_diagnosis("broken")
    first["evidence"] = [
        _project_evidence("README.md", "previous accepted fact"),
        _project_evidence("old.txt", "old rejected fact", status="rejected"),
    ]
    second = run_diagnosis("Python error details", previous_state=first)
    sources = [item["source"] for item in second["evidence"]]
    assert "README.md" in sources and "old.txt" in sources and "src/main.py" in sources
    assert [item["citation_id"] for item in second["evidence"]] == [
        f"E{index}" for index in range(1, len(second["evidence"]) + 1)
    ]
    assert second["evidence"][-1]["status"] == "rejected"


def test_accumulated_state_is_consumed_and_answer_is_not_reasked() -> None:
    previous = build_initial_state("device problem")
    previous["fault_category"] = "通用工程问题分析"
    previous["accumulated_symptoms"] = ["timeout"]
    previous["accumulated_environment"] = {"os": "Windows"}
    previous = append_assistant_turn(previous, "Need details", pending_question="Which runtime?")
    state = merge_user_turn(previous, "Python 3.11", environment={"python": "3.11"})
    state = normalize_request(state)
    state = classify_fault(state)
    state = check_information(state)
    assert "timeout" in state["symptoms"]
    assert state["environment"]["os"] == "Windows"
    assert state["environment"]["python"] == "3.11"
    assert state["needs_clarification"] is False


def test_sessions_do_not_leak_and_mismatch_is_rejected(fake_workflow) -> None:
    first = run_diagnosis("broken", session_id="one")
    other = run_diagnosis("single question", session_id="two")
    assert other["session_id"] == "two"
    assert other["confirmed_facts"] == []
    with pytest.raises(ValueError, match="session_id"):
        run_diagnosis("answer", previous_state=first, session_id="two")


def test_second_turn_validation_still_passes(fake_workflow) -> None:
    first = run_diagnosis("broken")
    second = run_diagnosis("Python error details", previous_state=first)
    validation = validate_answer_evidence(
        final_answer=second["final_answer"], evidence=second["evidence"], top_k=second["evidence_top_k"],
    )
    assert validation["valid"] is True
