# State 与会话能力审计

## 1. 当前真实 State

当前 `EngineeringAssistantState` 不是只保存 `messages`：事实上它完全没有 `messages` 字段。它保存单次运行的问题、分类、文本上下文、分析、回答、轨迹、实体和重试状态。

```python
class EngineeringAssistantState(TypedDict):
    user_question: str
    task_type: str
    retrieved_context: str
    knowledge_context: str
    vector_context: str
    analysis: str
    final_answer: str
    tool_history: list[str]
    matched_files: list[str]
    vector_matched_files: list[str]
    key_entities: list[str]
    missing_entities: list[str]
    search_query: str
    query_history: list[str]
    retry_count: int
    max_retry: int
    context_enough: bool
```

## 2. 能力逐项核对

| 状态能力 | 是否实现 | 说明 |
|---|---|---|
| 用户问题 | 是 | `user_question` |
| messages | 否 | 无聊天消息序列 |
| 设备类型 | 否 | 无字段、无抽取逻辑 |
| 故障分类 | 是 | `task_type`，规则分类 |
| 症状 | 否 | 只存在于原始问题文本 |
| 缺失信息 | 部分 | `missing_entities` 主要表示未命中文件/实体，不是完整待询问信息 |
| 候选原因 | 否 | `analysis` 有模板文本，但不是候选列表 |
| 调查计划 | 否 | 无 plan 字段和计划节点 |
| 工具结果 | 部分 | 合并进文本上下文；无逐次结构化结果 |
| 检索证据 | 部分 | 文本与文件名列表，无 Evidence 对象 |
| 置信度 | 否 | 无字段、无计算 |
| 风险等级 | 否 | 无字段、无检查 |
| 已执行步骤 | 否 | `tool_history` 只记录节点名，不代表用户已执行排障步骤 |
| 已排除原因 | 否 | 无字段 |
| 中断恢复 | 否 | 未配置 LangGraph checkpointer |
| 页面刷新保留 | 部分 | 磁盘历史可重读；当前诊断 State 不恢复 |
| 真正多轮延续 | 否 | 每次问题创建新 State |

## 3. Streamlit 与持久化

`streamlit_app.py` 的 `st.session_state` 仅保存 `question`。`run_agent` 每次重新 `build_workflow()` 并调用新的 `build_initial_state()`。

`src/utils/history_manager.py` 将每次运行保存为 JSONL 和 Markdown。记录包含问题、类型、充分性、重试、缺失实体、文件、工具、查询、知识预览和最终答案。它是**运行审计记录**，不是聊天记录，也不是可恢复的诊断快照。历史页面只能查看摘要，不能选择某次记录继续诊断。

## 4. 建议的 V2 State 草案（本轮不实施）

```python
class EvidenceItem(TypedDict):
    evidence_id: str
    source_type: Literal["project", "local_kb", "vector_kb", "user"]
    source: str
    locator: str | None
    content: str
    relevance: float | None
    supports: list[str]
    status: Literal["accepted", "rejected", "conflict", "unreviewed"]

class Hypothesis(TypedDict):
    hypothesis_id: str
    cause: str
    confidence: float
    supporting_evidence_ids: list[str]
    contradicting_evidence_ids: list[str]
    status: Literal["candidate", "confirmed", "eliminated"]

class InvestigationStep(TypedDict):
    step_id: str
    objective: str
    tool_name: str | None
    parameters: dict
    status: Literal["pending", "running", "done", "failed", "needs_user"]
    result_summary: str

class EngineeringAssistantState(TypedDict):
    session_id: str
    messages: list
    user_question: str
    device_type: str | None
    environment: dict
    fault_category: str
    symptoms: list[str]
    missing_information: list[str]
    evidence: list[EvidenceItem]
    hypotheses: list[Hypothesis]
    investigation_plan: list[InvestigationStep]
    completed_steps: list[str]
    eliminated_causes: list[str]
    confidence: float | None
    risk_level: Literal["low", "medium", "high", "unknown"]
    needs_clarification: bool
    next_question: str | None
    retry_count: int
    execution_budget: dict
    errors: list[dict]
    final_answer: str
```

迁移应渐进进行：V2.0 先新增结构化字段并保留旧字段兼容；V2.1 后再逐步停止用拼接字符串作为主数据源；V2.2 引入 checkpoint 和会话恢复。
