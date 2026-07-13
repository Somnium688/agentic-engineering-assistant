# Evidence Pipeline

```mermaid
flowchart LR
    A[ToolResult] --> B[Evidence Adapter]
    U[用户补充] --> C[EvidenceItem]
    B --> C
    C --> D[normalize_and_deduplicate]
    D --> E[filter_evidence]
    E --> F[rank_evidence]
    F --> G[accepted_evidence_for_prompt]
    G --> H[LLM / 规则回答]
    H --> I[validate_answer_evidence]
```

## 数据来源

Evidence 可来自项目文件、当前仓库本地知识库、外部 Chroma 向量库和用户补充。统一字段包括 evidence/citation ID、来源类型、source、locator、content、relevance、status、supports 与 metadata。

## 处理阶段

- 适配与规范化：把工具结果转换为 Evidence，并规范 source/content。
- 去重：以稳定内容/来源信息合并重复项，同时保留 merged sources、backends 等 metadata。
- 过滤：拒绝空内容、无效来源、失败工具结果；检查显式文件实体；本地知识使用 query token，向量知识使用默认 `0.5` relevance 阈值。
- 排序：按 accepted 状态、来源类型、直接项目证据、显式实体、相关度、locator、内容和跨来源支持进行确定性计分。
- 引用编号：排序后重新生成稳定的 `E1..En`。
- Prompt 选择：只选择 accepted Evidence，默认 top-k 为 8；State 中保留未入 Prompt 的 accepted 和全部 rejected 项。
- 校验：检查引用存在、状态、top-k 范围以及无证据强结论；生产回答不因校验器阻断，校验主要用于展示和离线评测。

该链路是可解释的工程启发式规则，不包含语义蕴含模型或学习型 reranker。
