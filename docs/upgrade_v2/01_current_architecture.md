# 当前真实架构

## 1. 当前目录结构

以下为审计时与运行有关的完整结构；`.venv`、`.git` 内容省略。

```text
agentic_engineering_assistant/
├── .env                         # 本地配置，已被 Git 忽略；内容未写入审计
├── .env.example                 # DeepSeek、Chroma、embedding 配置模板
├── .gitignore
├── README.md
├── requirements.txt
├── requirements-dev.txt
├── streamlit_app.py             # Streamlit 入口
├── data/knowledge_base/
│   ├── agent_project_notes.md
│   ├── python_env_notes.md
│   └── troubleshooting_notes.md
├── docs/                        # 架构、演示、版本、面试等文档
├── eval_results/                # 自定义评测 JSON 报告
├── outputs/
│   ├── history/agent_history.jsonl
│   └── reports/report_*.md
├── src/
│   ├── main.py                  # CLI/Agent 运行入口
│   ├── graph/
│   │   ├── state.py             # EngineeringAssistantState
│   │   ├── nodes.py             # 全部节点和路由函数
│   │   └── workflow.py          # StateGraph 构建与编译
│   ├── llm/client.py            # call_llm
│   ├── tools/
│   │   ├── code_search_tool.py
│   │   ├── file_reader_tool.py
│   │   ├── project_scanner_tool.py
│   │   ├── rag_search_tool.py
│   │   └── vector_rag_tool.py
│   └── utils/history_manager.py
└── tests/
    ├── eval_agent.py
    ├── eval_cases.json
    ├── challenge_cases.json
    └── test_vector_rag_tool.py
```

## 2. 入口、配置与持久化位置

| 职责 | 真实位置 | 说明 |
|---|---|---|
| Streamlit 启动 | `streamlit_app.py` | 命令：`streamlit run streamlit_app.py` |
| Agent CLI | `src/main.py:main` | 命令：`python -m src.main` |
| 图定义 | `src/graph/workflow.py:build_workflow` | 创建并 `compile()` StateGraph |
| State | `src/graph/state.py:EngineeringAssistantState` | TypedDict，24 个运行字段 |
| 节点/路由 | `src/graph/nodes.py` | 13 个图节点及两个条件路由函数 |
| 工具“注册” | 未采用 Tool registry | 工具函数被 `nodes.py` 直接 import 和调用 |
| 本地 RAG 调用 | `nodes.py:search_knowledge_base_node` | 调用 `tools/rag_search_tool.py` |
| 向量 RAG 调用 | `nodes.py:search_vector_knowledge_base_node` | 调用 `tools/vector_rag_tool.py` |
| LLM | `src/llm/client.py:call_llm` | DeepSeek OpenAI-compatible API |
| 环境变量 | `.env`、`.env.example` | 无集中 Settings 类 |
| 历史 | `outputs/history/agent_history.jsonl` | 单次运行 JSONL |
| 报告 | `outputs/reports/report_*.md` | 单次 Markdown 报告 |
| 测试/评测 | `tests/`、`eval_results/` | 自定义评测为主 |

## 3. 当前模块调用关系

```mermaid
flowchart TD
    UI[streamlit_app.py] --> WF[build_workflow]
    CLI[src/main.py] --> WF
    EVAL[tests/eval_agent.py] --> WF
    WF --> STATE[EngineeringAssistantState]
    WF --> NODES[src/graph/nodes.py]
    NODES --> SCAN[scan_project_tree]
    NODES --> SEARCH[search_code_files]
    NODES --> READ[read_text_file]
    NODES --> KRAG[search_knowledge_base]
    NODES --> VRAG[search_vector_knowledge_base]
    VRAG --> CHROMA[(外部/本地 Chroma 目录)]
    VRAG --> EMB[本地 HuggingFace embedding]
    NODES --> LLM[call_llm]
    LLM --> DS[DeepSeek API]
    UI --> HIST[history_manager]
    CLI --> HIST
    HIST --> JSONL[(agent_history.jsonl)]
    HIST --> REPORT[(Markdown reports)]
```

## 4. 重要架构事实

- 工具不是 LangChain `@tool`、ToolNode 或模型 function calling；这是固定工作流中直接调用的 Python 函数。
- Streamlit、CLI、评测各自维护一份相似的初始 State。
- Streamlit 每次提交都重新调用 `build_workflow()`，未缓存 compiled graph。
- 外部 Chroma 默认指向相邻项目 `../rag_agent_knowledge_assistant/data/chroma`；该部署布局是否在其他环境存在，未确认。
- 当前没有 API/service 层，没有 FastAPI，没有 Docker 文件。
