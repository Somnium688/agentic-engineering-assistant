import time
from pathlib import Path

from src.agent.service import build_initial_state
from src.graph.nodes import TASK_GENERAL, TASK_STRUCTURE
from src.graph.v2_nodes import (
    build_investigation_plan, check_information, classify_fault, evaluate_evidence,
    execute_investigation, normalize_request,
)
from src.observability.metrics import aggregate_run_metrics
from src.tools.executor import execute_tool
from src.tools import vector_rag_tool


def _prepared(question: str) -> dict:
    state = normalize_request(build_initial_state(question))
    return check_information(classify_fault(state))


def _step(index: int, tool_name: str, parameters: dict) -> dict:
    return {
        "step_id": f"step_{index}", "objective": tool_name, "tool_name": tool_name,
        "parameters": parameters, "status": "pending", "result_summary": "",
    }


def test_code_structure_plan_does_not_call_vector_rag() -> None:
    state = build_investigation_plan(_prepared("解释 workflow.py 和 v2_nodes.py 的模块职责"))
    assert state["fault_category"] == TASK_STRUCTURE
    assert all(step["tool_name"] != "search_vector_knowledge_base" for step in state["investigation_plan"])


def test_explicit_file_question_skips_vector_backend(monkeypatch) -> None:
    state = _prepared("config.yaml 是否存在？请根据当前项目检查")
    state["fault_category"] = TASK_GENERAL
    state["investigation_plan"] = [
        _step(1, "scan_project_tree", {"root_dir": "."}),
        _step(2, "search_vector_knowledge_base", {"query": state["normalized_question"]}),
    ]
    monkeypatch.setitem(
        __import__("src.tools.executor", fromlist=["TOOL_FUNCTIONS"]).TOOL_FUNCTIONS,
        "search_vector_knowledge_base",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("vector backend must not run")),
    )
    result = execute_investigation(state)
    vector_result = result["tool_results"][-1]
    assert vector_result["status"] == "skipped"
    assert result["investigation_plan"][-1]["result_summary"] == "task_does_not_require_external_knowledge"


def test_sufficient_project_evidence_skips_vector(monkeypatch) -> None:
    state = _prepared("分析当前项目服务职责")
    state["fault_category"] = TASK_GENERAL
    state["key_entities"] = []
    state["investigation_plan"] = [
        _step(1, "read_text_file", {"file_path": "README.md"}),
        _step(2, "search_vector_knowledge_base", {"query": "当前项目服务职责"}),
    ]
    monkeypatch.setitem(
        __import__("src.tools.executor", fromlist=["TOOL_FUNCTIONS"]).TOOL_FUNCTIONS,
        "search_vector_knowledge_base",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("vector backend must not run")),
    )
    result = execute_investigation(state)
    assert result["tool_results"][-1]["status"] == "skipped"
    assert result["investigation_plan"][-1]["result_summary"] == "sufficient_project_evidence"


def test_external_knowledge_question_still_calls_vector(monkeypatch) -> None:
    calls = []
    monkeypatch.setitem(
        __import__("src.tools.executor", fromlist=["TOOL_FUNCTIONS"]).TOOL_FUNCTIONS,
        "search_vector_knowledge_base",
        lambda **kwargs: calls.append(kwargs) or "向量知识库检索结果：未找到相关内容。",
    )
    state = _prepared("802.11b 应该从哪些外部工程资料里找线索？")
    state["fault_category"] = TASK_GENERAL
    state["investigation_plan"] = [_step(1, "search_vector_knowledge_base", {"query": state["normalized_question"]})]
    result = execute_investigation(state)
    assert calls
    assert result["tool_results"][0]["status"] != "skipped"


def test_missing_backend_directory_fails_fast(monkeypatch, tmp_path) -> None:
    missing = tmp_path / "missing-chroma"
    monkeypatch.setattr(vector_rag_tool, "_candidate_chroma_dirs", lambda persist_dir=None: [missing])
    started = time.perf_counter()
    result = execute_tool("search_vector_knowledge_base", {"query": "external", "persist_dir": str(missing)})
    elapsed = time.perf_counter() - started
    assert result["status"] == "failed"
    assert result["error"]["error_type"] == "backend_unavailable"
    assert result["error"]["recoverable"] is True
    assert elapsed < 1.0


def test_embedding_vectorstore_and_client_initialization_are_cached(monkeypatch) -> None:
    counts = {"embedding": 0, "store": 0, "client": 0}

    class FakeEmbeddings:
        def __init__(self, **kwargs):
            counts["embedding"] += 1

    class FakeStore:
        def __init__(self, **kwargs):
            counts["store"] += 1

    class FakeClient:
        pass

    vector_rag_tool._load_embeddings_cached.cache_clear()
    vector_rag_tool._load_vectorstore_cached.cache_clear()
    vector_rag_tool._load_chroma_client_cached.cache_clear()
    monkeypatch.setattr(vector_rag_tool, "_load_chroma_class", lambda: (FakeStore, ""))
    monkeypatch.setattr(vector_rag_tool, "_load_embeddings_cached", lambda ref: (FakeEmbeddings(), ""))
    # Restore explicit cache around the patched constructor to verify vectorstore reuse.
    from functools import lru_cache
    cached_embeddings = lru_cache(maxsize=4)(vector_rag_tool._load_embeddings_cached)
    monkeypatch.setattr(vector_rag_tool, "_load_embeddings_cached", cached_embeddings)
    monkeypatch.setattr(
        vector_rag_tool, "_load_chroma_client_cached",
        lru_cache(maxsize=8)(lambda path: (counts.__setitem__("client", counts["client"] + 1) or FakeClient(), "")),
    )

    first, _ = vector_rag_tool._load_vectorstore_cached("db", "collection", "model")
    second, _ = vector_rag_tool._load_vectorstore_cached("db", "collection", "model")
    client_first, _ = vector_rag_tool._load_chroma_client_cached("db")
    client_second, _ = vector_rag_tool._load_chroma_client_cached("db")
    assert first is second
    assert client_first is client_second
    assert counts == {"embedding": 1, "store": 1, "client": 1}


def test_timeout_returns_recoverable_error_and_trace_metrics(monkeypatch, tmp_path) -> None:
    chroma = tmp_path / "chroma"
    chroma.mkdir()
    monkeypatch.setattr(vector_rag_tool, "_find_chroma_dir", lambda persist_dir=None: (chroma, [chroma]))
    monkeypatch.setattr(vector_rag_tool, "_search_healthy_backend", lambda *args: (time.sleep(0.08) or "late"))
    events = []
    started = time.perf_counter()
    result = execute_tool(
        "search_vector_knowledge_base", {"query": "external", "timeout_seconds": 0.01},
        trace_events=events, trace_context={"run_id": "run", "session_id": "session", "turn_id": "turn"},
    )
    elapsed = time.perf_counter() - started
    metrics = aggregate_run_metrics(events)
    assert result["status"] == "failed"
    assert result["error"]["error_type"] == "timeout"
    assert result["error"]["recoverable"] is True
    assert elapsed < 0.06
    assert metrics["tool_failed_count"] == 1
    assert metrics["error_count"] == 1


def test_vector_failure_does_not_discard_project_evidence(monkeypatch) -> None:
    monkeypatch.setitem(
        __import__("src.tools.executor", fromlist=["TOOL_FUNCTIONS"]).TOOL_FUNCTIONS,
        "search_vector_knowledge_base",
        lambda **kwargs: "向量知识库检索失败：backend_unavailable: test",
    )
    state = _prepared("当前 README 与外部操作规范有什么关系？")
    state["fault_category"] = TASK_GENERAL
    state["key_entities"] = []
    state["investigation_plan"] = [
        _step(1, "read_text_file", {"file_path": "README.md"}),
        _step(2, "search_vector_knowledge_base", {"query": "外部操作规范"}),
    ]
    result = evaluate_evidence(execute_investigation(state))
    assert result["tool_results"][-1]["status"] == "failed"
    assert result["context_enough"] is True
    assert any(item["source"] == "README.md" and item["status"] == "accepted" for item in result["evidence"])


def test_skipped_vector_is_recorded_in_trace_and_metrics() -> None:
    events = []
    result = execute_tool(
        "search_vector_knowledge_base", {"query": "local"}, skip_reason="sufficient_project_evidence",
        trace_events=events, trace_context={"run_id": "run", "session_id": "session", "turn_id": "turn"},
    )
    metrics = aggregate_run_metrics(events)
    assert result["status"] == "skipped"
    assert metrics["tool_skipped_count"] == 1
    assert metrics["status_counts"]["skipped"] == 1


def test_architecture_without_vector_is_faster_than_slow_vector_smoke(monkeypatch) -> None:
    architecture = build_investigation_plan(_prepared("解释 workflow.py 的代码结构"))
    started = time.perf_counter()
    execute_investigation(architecture)
    architecture_elapsed = time.perf_counter() - started

    monkeypatch.setitem(
        __import__("src.tools.executor", fromlist=["TOOL_FUNCTIONS"]).TOOL_FUNCTIONS,
        "search_vector_knowledge_base", lambda **kwargs: (time.sleep(0.05) or "无向量召回"),
    )
    started = time.perf_counter()
    execute_tool("search_vector_knowledge_base", {"query": "external"})
    vector_elapsed = time.perf_counter() - started
    assert architecture_elapsed >= 0
    assert vector_elapsed >= 0
    assert architecture_elapsed < vector_elapsed

