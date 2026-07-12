# V2.1 Evidence 去重与稳定引用编号实施日志

> 实施日期：2026-07-12。范围仅限 V2.1 第二个小任务：统一 Evidence 去重、信息合并和稳定展示编号。

## 1. 完成内容

- 新增独立模块 `src/evidence/normalization.py`，没有把去重逻辑堆入 `v2_nodes.py`。
- 项目文件、本地关键词 RAG、Chroma RAG 产生的 Evidence 在 `evaluate_evidence` 开始时统一规范化和去重。
- `EvidenceItem` 新增 `citation_id` 字段；保留证据按稳定顺序编号为 `E1`、`E2`、`E3`。
- 最终回答中的事实与证据详情优先显示 `[E1]` 等引用编号，未修改页面。
- 两个 RAG 底层检索实现均未修改。

## 2. 规范化与判重规则

判重全部使用确定性字符串算法，没有引入 embedding、LLM 或其他模型：

1. `source`：去除首尾空白，统一路径分隔符，折叠重复 `/`，去除开头 `./`，比较时忽略大小写。
2. `locator`：去除空白并忽略大小写后比较。
3. `content`：折叠连续空白并忽略大小写后比较。
4. 规范化 content 完全相同，视为重复。
5. 同一规范化 source 且 locator 相同，视为重复。
6. 同一规范化 source 的片段满足以下任一条件时视为高度重叠：
   - 较短片段不少于 24 个字符、被较长片段完整包含，且长度比例不低于 0.8；
   - `SequenceMatcher` 字符串相似度不低于 0.88。

不同来源出现完全相同文本时保留一个证据组，不会把所有证据删除；全部原来源写入 `metadata.merged_sources`，用于保留交叉来源信息。

## 3. 重复证据合并策略

- 优先保留 content 更完整的条目；随后依次比较 locator、有效 metadata 数量和 relevance 是否存在。
- 完整度相同则保留输入顺序中更早的条目，保证确定性。
- `supports` 按首次出现顺序去重合并。
- metadata 缺失值由另一条补齐；冲突值转为稳定的有序列表，不静默覆盖。
- `metadata.merged_sources` 保存所有原始 source。
- `metadata.source_types` 保存所有 source_type。
- `metadata.backends` 保存 keyword、chroma 等 backend 信息。
- 输入 Evidence 使用深拷贝处理，不原地修改调用方数据。

## 4. 稳定引用编号

去重分组保持首次出现位置。全部合并结束后，按保留组顺序依次赋值 `E1...En`。因此相同内容和相同输入顺序必然得到相同引用编号；随机 `evidence_id` 不参与编号排序。

最终回答的证据来源与证据详情优先使用 `citation_id`；对旧数据仍保留 source_type 回退显示。

## 5. pytest

新增 `tests/test_evidence_normalization.py`，覆盖：

- 完全重复；
- 同 source + locator 重复并保留更完整片段；
- 本地 RAG 与 Chroma RAG 重复内容及 backend/source_type 合并；
- 不同来源相同文本至少保留一个证据组，并记录全部来源；
- 同来源高度重叠片段、metadata 和 supports 合并；
- 相同输入顺序下编号稳定且不修改原输入；
- 最终回答优先展示稳定引用编号。

仅运行本任务相关 pytest：

```text
.\.venv\Scripts\python.exe -m pytest -q tests/test_evidence_normalization.py tests/test_rag_evidence_adapter.py tests/test_v2_models_and_service.py
20 passed in 0.35s
```

随后运行：

```text
git diff --check
```

检查通过。Git 仅提示现有 Windows 工作区下 LF 将来可能转换为 CRLF，不属于 diff 错误。

## 6. 明确未实施

- 未修改本地关键词 RAG 或 Chroma RAG 底层检索；
- 未增加 score threshold 或证据过滤阈值；
- 未做重排；
- 未做 embedding/模型语义去重；
- 未做混合检索；
- 未修改页面；
- 未继续实施 V2.1 其他任务。
