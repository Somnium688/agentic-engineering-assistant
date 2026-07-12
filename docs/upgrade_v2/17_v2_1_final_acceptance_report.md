# V2.1 最终验收报告

> 验收日期：2026-07-12。范围覆盖 V2.1 五个小任务：RAG Evidence 统一、证据去重与稳定编号、接纳过滤、确定性排序、引用完整性与一致性评测。

## 1. 最终结论

**V2.1 正式通过。建议进入 V2.2，但应继续保留现有确定性评测作为回归门槛。**

验收依据：全量 pytest 通过；regression 和 challenge 均达到 100%；新增 citation validation 在两套离线数据上均达到 100%；`git diff --check` 通过。两个 RAG 后端仍被保留，页面未重做，所有 V2.1 Evidence 处理均位于独立模块。

## 2. V2.1 交付汇总

| 小任务 | 主要交付 | 状态 |
|---|---|---|
| RAG Evidence 统一 | 本地关键词和 Chroma 结果适配为统一 EvidenceItem；区分成功、空、错误 | 通过 |
| 去重与稳定引用 | source/locator/content 规范化、重复合并、稳定 citation_id | 通过 |
| 接纳规则 | project/local_kb/vector_kb 分型审核、集中阈值、拒绝原因 | 通过 |
| 确定性排序 | 状态、来源、明确实体、相关性、locator、多来源支持排序；Prompt top-k | 通过 |
| 引用一致性 | 独立 validation、结构化结果、pytest、离线评测维度 | 通过 |

## 3. pytest 最终结果

引用与相邻 Evidence 链路：

```text
47 passed in 0.41s
```

全量 pytest：

```text
51 passed in 4.35s
```

覆盖了正常/空/错误 RAG 结果、去重合并、稳定编号、阈值过滤、明确文件约束、确定性排序、Prompt top-k、引用存在性、accepted/rejected 一致性及规则降级答案。

## 4. regression 最终结果

```text
Total: 25
Passed: 25
Failed: 0
Pass rate: 100.0%
citation_validation_rate: 100.0%
```

task type、context enough、missing entities、tool history、matched files、answer keywords、vector tool 和 citation validation 指标均为 100%。

## 5. challenge 最终结果

```text
Total: 14
Passed: 14
Failed: 0
Pass rate: 100.0%
citation_validation_rate: 100.0%
```

模糊启动、API Key、依赖已安装但导入失败、README/运行时差异、缺失 Docker/配置、外部向量资料、RAG 项目关系、Trace 解释、上下文不足、Prompt Evidence 和模糊仿真问题均通过。

## 6. 引用验证结果

离线 validation 已确认当前评测输出满足：

- 引用 ID 存在、唯一并与排序一致；
- 被引用 Evidence 为 accepted；
- rejected Evidence 不进入规则答案；
- top-k 外 Evidence 不被引用；
- 引用目标 content/source 有效；
- 已确认事实具有有效引用；
- 无 Evidence 时不输出强确定结论；
- 明确文件缺失时不以普通目录扫描冒充存在证据。

validation 只用于测试和离线评测，没有成为生产运行时阻断器。

## 7. 已知限制

- consistency 是确定性格式与启发式规则校验，不等价于自然语言事实蕴含证明；它能确认引用目标有效，但不能完整证明每个句子都被 Evidence 语义支持。
- 自由生成的 LLM 答案可能改变 Markdown 标题或引用风格；当前 validation 支持中文/英文约定标题和 `[E<number>]`，未覆盖所有写作变体。
- local_kb token 判断、向量阈值和排序权重是工程默认值，尚未通过更大标注语料调参。
- Chroma relevance 来源于 distance 的确定性映射；不同向量后端的 score 语义若改变，需要同步校准。
- Prompt 默认只使用前 8 条 accepted Evidence；其余 accepted Evidence 保留在 State 并形成未引用 warning。
- 当前 regression 25 例、challenge 14 例规模有限，100% 只表示现有规则型数据集全部通过。
- 尚无跨请求多轮会话、checkpoint、会话恢复或并发持久化验收。

## 8. 是否建议进入 V2.2

**建议进入 V2.2。**

理由：V2.1 的结构化 Evidence 主链已经形成闭环——统一转换、去重、过滤、排序、引用和离线一致性校验均有定向测试与完整回归保障。进入 V2.2 时建议：

1. 保持本次 `51` 项 pytest 及两套评测为回归门槛；
2. 不在引入多轮/checkpoint 时破坏 citation_id、accepted/rejected 和 top-k 契约；
3. 为跨轮 Evidence 合并、引用稳定性和旧 checkpoint schema 增加迁移测试；
4. 后续如修改阈值或排序权重，应以固定标注集验证，而不是只凭单例调参。

本次验收完成后停止；未开始多轮会话、checkpoint 或其他 V2.2 实现。
