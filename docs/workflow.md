# LangGraph V2 工作流

默认 `build_workflow()` 构建 V2 图；V1 图仅保留为显式 `version="v1"` 回滚路径。

```mermaid
flowchart TD
    A[normalize_request] --> B[classify_fault]
    B --> C[check_information]
    C -->|needs clarification| D[ask_clarification]
    C -->|enough to investigate| E[build_investigation_plan]
    E --> F[execute_investigation]
    F --> G[evaluate_evidence]
    G -->|insufficient| D
    G -->|answerable| H[generate_answer_v2]
    D --> X((END))
    H --> X
```

## 节点职责

1. `normalize_request`：清理当前输入并提取关键实体。
2. `classify_fault`：确定故障类别、症状与环境线索。
3. `check_information`：判断是否必须先向用户追问。
4. `ask_clarification`：生成澄清问题，设置 pending/awaiting 状态并结束当前轮。
5. `build_investigation_plan`：按问题类别生成有限的结构化工具步骤。
6. `execute_investigation`：通过统一 executor 顺序执行步骤，受 `max_tool_calls` 预算限制。
7. `evaluate_evidence`：规范化去重、过滤和排序 Evidence，计算充分性与置信度。
8. `generate_answer_v2`：只把 accepted top-k Evidence 放入 Prompt；LLM 失败时生成规则型回答。

每个节点由 trace wrapper 记录开始、完成或失败事件。图内没有无限循环，也没有在 Evidence 评估后自动重新规划；证据不足会追问并结束本轮，等待下一次显式输入。
