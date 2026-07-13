from langgraph.graph import END, StateGraph

from src.graph.nodes import (
    analyze_problem,
    generate_answer,
    judge_context_enough,
    plan_task,
    read_source_files,
    retrieve_context,
    route_after_judge,
    route_tools,
    route_tools_node,
    rewrite_query,
    scan_project,
    search_knowledge_base_node,
    search_vector_knowledge_base_node,
    search_env_config,
    search_imports,
)
from src.graph.state import EngineeringAssistantState
from src.observability.trace import append_trace_event, fail_event, finish_event, start_event


def _traced_node(name, function):
    def wrapped(state):
        try:
            event = start_event(run_id=state.get("run_id", ""), session_id=state.get("session_id", ""),
                                turn_id=state.get("turn_id", ""), event_type="node", name=name,
                                input_summary={"node": name})
        except Exception:
            event = None
        try:
            result = function(state)
        except Exception as exc:
            if event is not None:
                try:
                    state["trace_events"] = append_trace_event(state.get("trace_events"), fail_event(event, exc))
                except Exception:
                    pass
            raise
        if event is not None:
            try:
                result["trace_events"] = append_trace_event(result.get("trace_events", state.get("trace_events")),
                                                              finish_event(event, {"node": name}))
            except Exception:
                pass
        return result
    wrapped.__name__ = getattr(function, "__name__", name)
    return wrapped


def build_v1_workflow():
    """Build and compile the legacy dynamic engineering assistant workflow."""
    workflow = StateGraph(EngineeringAssistantState)

    workflow.add_node("plan_task", plan_task)
    workflow.add_node("route_tools", route_tools_node)
    workflow.add_node("scan_project", scan_project)
    workflow.add_node("search_imports", search_imports)
    workflow.add_node("search_env_config", search_env_config)
    workflow.add_node("read_source_files", read_source_files)
    workflow.add_node("retrieve_context", retrieve_context)
    workflow.add_node("search_knowledge_base", search_knowledge_base_node)
    workflow.add_node("search_vector_knowledge_base", search_vector_knowledge_base_node)
    workflow.add_node("judge_context_enough", judge_context_enough)
    workflow.add_node("rewrite_query", rewrite_query)
    workflow.add_node("analyze_problem", analyze_problem)
    workflow.add_node("generate_answer", generate_answer)

    workflow.set_entry_point("plan_task")
    workflow.add_edge("plan_task", "route_tools")
    workflow.add_conditional_edges(
        "route_tools",
        route_tools,
        {
            "scan_project": "scan_project",
            "search_imports": "search_imports",
            "search_env_config": "search_env_config",
            "read_source_files": "read_source_files",
            "retrieve_context": "retrieve_context",
        },
    )

    for tool_node in [
        "scan_project",
        "search_imports",
        "search_env_config",
        "read_source_files",
        "retrieve_context",
    ]:
        workflow.add_edge(tool_node, "search_knowledge_base")

    workflow.add_edge("search_knowledge_base", "search_vector_knowledge_base")
    workflow.add_edge("search_vector_knowledge_base", "judge_context_enough")

    workflow.add_conditional_edges(
        "judge_context_enough",
        route_after_judge,
        {
            "rewrite_query": "rewrite_query",
            "analyze_problem": "analyze_problem",
        },
    )
    workflow.add_edge("rewrite_query", "route_tools")
    workflow.add_edge("analyze_problem", "generate_answer")
    workflow.add_edge("generate_answer", END)

    return workflow.compile()


def build_v2_workflow():
    from src.graph.v2_nodes import (
        ask_clarification, build_investigation_plan, check_information, classify_fault,
        evaluate_evidence, execute_investigation, generate_answer_v2, normalize_request,
        route_after_evidence, route_after_information,
    )

    workflow = StateGraph(EngineeringAssistantState)
    workflow.add_node("normalize_request", _traced_node("normalize_request", normalize_request))
    workflow.add_node("classify_fault", _traced_node("classify_fault", classify_fault))
    workflow.add_node("check_information", _traced_node("check_information", check_information))
    workflow.add_node("ask_clarification", _traced_node("ask_clarification", ask_clarification))
    workflow.add_node("build_investigation_plan", _traced_node("build_investigation_plan", build_investigation_plan))
    workflow.add_node("execute_investigation", _traced_node("execute_investigation", execute_investigation))
    workflow.add_node("evaluate_evidence", _traced_node("evaluate_evidence", evaluate_evidence))
    workflow.add_node("generate_answer_v2", _traced_node("generate_answer_v2", generate_answer_v2))
    workflow.set_entry_point("normalize_request")
    workflow.add_edge("normalize_request", "classify_fault")
    workflow.add_edge("classify_fault", "check_information")
    workflow.add_conditional_edges("check_information", route_after_information, {
        "ask_clarification": "ask_clarification", "build_investigation_plan": "build_investigation_plan",
    })
    workflow.add_edge("build_investigation_plan", "execute_investigation")
    workflow.add_edge("execute_investigation", "evaluate_evidence")
    workflow.add_conditional_edges("evaluate_evidence", route_after_evidence, {
        "ask_clarification": "ask_clarification", "generate_answer_v2": "generate_answer_v2",
    })
    workflow.add_edge("ask_clarification", END)
    workflow.add_edge("generate_answer_v2", END)
    return workflow.compile()


def build_workflow(version: str = "v2"):
    """Build V2 by default while retaining the V1 graph for rollback."""
    if version.lower() == "v1":
        return build_v1_workflow()
    if version.lower() == "v2":
        return build_v2_workflow()
    raise ValueError(f"不支持的工作流版本：{version}")
