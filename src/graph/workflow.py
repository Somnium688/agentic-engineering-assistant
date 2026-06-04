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


def build_workflow():
    """Build and compile the V1.3.1 dynamic engineering assistant workflow."""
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
