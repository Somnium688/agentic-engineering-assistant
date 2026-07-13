# 系统架构

本文对应 Agentic Engineering Assistant 2.3.0 的当前代码。

```mermaid
flowchart TB
    subgraph Entry[交互入口]
      CLI[src/main.py]
      UI[streamlit_app.py]
      EV[tests/eval_agent.py]
    end
    Entry --> Service[src/agent/service.py]
    Service --> Graph[src/graph/workflow.py]
    Graph --> Nodes[src/graph/v2_nodes.py]
    Nodes --> Executor[src/tools/executor.py]
    Executor --> Tools[项目 / 文件 / 本地 RAG / Chroma]
    Nodes --> Evidence[src/evidence/*]
    Nodes --> LLM[src/llm/client.py]
    Service --> Storage[src/storage/session_store.py]
    Service --> Obs[src/observability/*]
    CLI --> History[src/utils/history_manager.py]
    UI --> History
```

## 分层职责

- 入口层：CLI 单轮运行；Streamlit 管理交互、手动恢复和展示；评测入口复用已编译 V2 图。
- 服务层：构造 State、继续上一轮、调用图、追加消息、聚合指标并按需持久化。
- 编排层：默认 V2 LangGraph 执行规范化、分类、完整性检查、计划、调查、Evidence 评估和回答。
- 工具层：以统一执行器隔离参数校验、异常、状态和 Trace，访问项目文件、本地知识库与可选 Chroma。
- Evidence 层：统一多来源数据，执行去重、过滤、排序、top-k 和引用验证。
- 存储层：SQLite upsert 每个 session 的最新完整 State；JSONL/Markdown 是独立运行输出。
- 可观测层：TraceEvent 记录 workflow/node/tool/llm/storage/validation 等本地事件并聚合指标。

## 版本与数据边界

`src/core/version.py` 分开定义应用版本、State schema 和评测报告 schema。应用当前为 `2.3.0`；两个 schema 当前均为 `2.3`，但生命周期和用途不同。`src/core/config.py` 集中默认数据库路径、Evidence 阈值/top-k、Trace 摘要限制和运行预算。

State 同时包含本轮诊断字段、跨轮会话字段、Evidence、工具结果、Trace 和指标。SQLite 兼容层可补齐旧 checkpoint 缺失的会话字段，并拒绝未来 schema。

## 运行边界

系统当前没有 HTTP API、容器部署、分布式存储、自动 session 恢复或外部 Trace 后端。外部 Chroma 和 LLM 都是可失败依赖；错误会被结构化隔离，LLM 可降级为规则回答。
