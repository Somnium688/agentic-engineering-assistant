from pathlib import Path

from src.agent.service import build_initial_state, get_compiled_workflow, run_diagnosis
from src.graph.nodes import TASK_DEPENDENCY, TASK_STRUCTURE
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
    assert state["schema_version"] == "2.3"
    assert state["session_id"] == "session-test"
    assert state["task_type"] == ""
    assert state["investigation_plan"] == []
    assert state["evidence"] == []
    assert state["execution_budget"]["max_tool_calls"] == 8


def test_dependency_error_does_not_request_clarification() -> None:
    state = check_information(_prepared("ModuleNotFoundError: No module named 'dotenv'"))
    assert state["fault_category"] == TASK_DEPENDENCY
    assert state["needs_clarification"] is False


def test_vague_startup_requests_details_without_tool_or_llm_calls(monkeypatch) -> None:
    def unexpected_call(*args, **kwargs):
        raise AssertionError("clarification path must not call tools or LLM")

    monkeypatch.setattr("src.graph.v2_nodes.execute_tool", unexpected_call)
    monkeypatch.setattr("src.graph.v2_nodes.call_llm", unexpected_call)
    result = run_diagnosis("我的项目启动失败了，帮我排查")

    assert result["fault_category"] != TASK_DEPENDENCY
    assert result["needs_clarification"] is True
    assert result["context_enough"] is False
    assert result["confidence"] <= 0.2
    assert result["investigation_plan"] == []
    assert result["tool_history"] == []
    assert result["tool_results"] == []
    assert {"实际启动命令", "完整错误信息或 Traceback", "执行命令时所在目录"} <= set(result["missing_information"])


def test_project_architecture_classification_and_targeted_plan() -> None:
    question = "解释当前项目的 V2 工作流、Evidence pipeline 和 SQLite 会话恢复分别由哪些模块负责"
    state = _prepared(question)
    assert state["fault_category"] == TASK_STRUCTURE

    checked = check_information(state)
    assert checked["needs_clarification"] is False
    planned = build_investigation_plan(checked)
    parameters = [step["parameters"] for step in planned["investigation_plan"]]
    serialized = repr(parameters).lower()

    for path in (
        "src/graph/workflow.py", "src/graph/v2_nodes.py",
        "src/storage/session_store.py", "src/agent/service.py", "src/models/session.py",
        "streamlit_app.py", "docs/evidence_pipeline.md", "docs/multiturn_sessions.md",
    ):
        assert path in serialized
    assert "requirements.txt" not in serialized
    assert "import " not in serialized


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
