from pathlib import Path

from src.agent.service import build_initial_state, get_compiled_workflow
from src.graph.v2_nodes import (
    build_investigation_plan,
    check_information,
    classify_fault,
    evaluate_evidence,
    generate_answer_v2,
    normalize_request,
)


def _prepared(question: str) -> dict:
    state = build_initial_state(question)
    state = normalize_request(state)
    return classify_fault(state)


def test_initial_state_contains_v1_and_v2_fields() -> None:
    state = build_initial_state("test", session_id="session-test")
    assert state["schema_version"] == "2.2"
    assert state["session_id"] == "session-test"
    assert state["task_type"] == ""
    assert state["investigation_plan"] == []
    assert state["evidence"] == []
    assert state["execution_budget"]["max_tool_calls"] == 8


def test_dependency_error_does_not_request_clarification() -> None:
    state = check_information(_prepared("ModuleNotFoundError: No module named 'dotenv'"))
    assert state["needs_clarification"] is False


def test_vague_device_problem_requests_clarification() -> None:
    state = check_information(_prepared("设备坏了怎么办"))
    assert state["needs_clarification"] is True
    assert "设备或软件类型" in state["missing_information"]


def test_plan_only_uses_allowed_tools() -> None:
    state = build_investigation_plan(_prepared("ModuleNotFoundError: No module named 'dotenv'"))
    allowed = {"scan_project_tree", "search_code_files", "read_text_file", "search_knowledge_base", "search_vector_knowledge_base"}
    assert state["investigation_plan"]
    assert {step["tool_name"] for step in state["investigation_plan"]} <= allowed


def test_no_evidence_is_not_enough() -> None:
    state = evaluate_evidence(build_initial_state("明确问题"))
    assert state["context_enough"] is False
    assert state["confidence"] < 0.5


def test_zero_budget_workflow_terminates() -> None:
    app = get_compiled_workflow("v2")
    result = app.invoke(build_initial_state("ModuleNotFoundError: No module named 'dotenv'", max_tool_calls=0))
    assert result["context_enough"] is False
    assert result["node_history"][-1] == "ask_clarification"


def test_llm_failure_uses_rule_fallback(monkeypatch) -> None:
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", lambda prompt: "LLM_ERROR: test failure")
    state = build_initial_state("ModuleNotFoundError: No module named 'dotenv'")
    state["fault_category"] = "依赖安装问题"
    result = generate_answer_v2(state)
    assert "问题判断" in result["final_answer"]
    assert "规则降级" in result["final_answer"]


def test_all_entrypoints_import_shared_service() -> None:
    root = Path(__file__).resolve().parents[1]
    assert "src.agent.service" in (root / "streamlit_app.py").read_text(encoding="utf-8")
    assert "src.agent.service" in (root / "src/main.py").read_text(encoding="utf-8")
    assert "src.agent.service" in (root / "tests/eval_agent.py").read_text(encoding="utf-8")
