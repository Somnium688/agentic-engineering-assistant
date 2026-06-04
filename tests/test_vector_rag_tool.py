from src.tools.vector_rag_tool import search_vector_knowledge_base


def main() -> None:
    queries = [
        "仿真测试",
        "simulation_test_note",
        "ModuleNotFoundError",
        "API key",
        "802.11b",
        "wifi.sbx",
    ]

    for query in queries:
        print("=" * 80)
        print(f"Query: {query}")
        print("=" * 80)
        print(search_vector_knowledge_base(query, top_k=3))
        print()


if __name__ == "__main__":
    main()
