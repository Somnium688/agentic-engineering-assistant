from src.graph.workflow import build_workflow
from src.utils.history_manager import save_run_outputs


def main() -> None:
    print("Agentic Engineering Assistant V1.3.1")
    user_question = input("请输入一个工程报错或排障问题：").strip()

    if not user_question:
        print("未输入问题，程序结束。")
        return

    app = build_workflow()
    result = app.invoke(
        {
            "user_question": user_question,
            "task_type": "",
            "retrieved_context": "",
            "knowledge_context": "",
            "vector_context": "",
            "analysis": "",
            "final_answer": "",
            "tool_history": [],
            "matched_files": [],
            "vector_matched_files": [],
            "key_entities": [],
            "missing_entities": [],
            "search_query": "",
            "query_history": [],
            "retry_count": 0,
            "max_retry": 2,
            "context_enough": False,
        }
    )

    print("\n=== 任务类型 ===")
    print(result["task_type"])

    print("\n=== 分析过程 ===")
    print(result["analysis"])

    print("\n=== 最终回答 ===")
    print(result["final_answer"])

    try:
        history_path, report_path = save_run_outputs(result)
        print("\n=== 保存结果 ===")
        print(f"历史记录：{history_path}")
        print(f"Markdown 报告：{report_path}")
    except Exception as exc:
        print("\n=== 保存结果 ===")
        print(f"保存历史或报告失败，但 Agent 主流程已完成：{exc}")


if __name__ == "__main__":
    main()
