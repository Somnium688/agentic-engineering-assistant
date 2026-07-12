# V2.1 引用完整性与证据一致性实施日志

> 实施日期：2026-07-12。范围仅限 V2.1 第五个小任务：新增确定性引用/证据校验并接入 pytest 与离线评测。validation 不进入生产回答阻断路径。

## 1. 完成内容

- 新增 `src/evidence/validation.py`。
- 新增结构化 `ValidationResult`。
- 新增 `tests/test_evidence_validation.py`。
- 将 validation 接入 `tests/eval_agent.py`，新增逐案例校验详情与 `citation_validation_rate` 指标。
- 未新增检索、过滤、排序、页面或模型能力。
- 未修改本地关键词 RAG 和 Chroma RAG 底层实现。

## 2. 结构化结果

validation 固定返回：

```text
valid
errors
warnings
cited_ids
accepted_ids
rejected_ids
uncited_accepted_ids
```

errors 表示一致性契约失败；未引用但仍保留在 State 的 accepted Evidence 进入 warnings，不直接判失败。

## 3. 确定性检查

当前实现检查：

- 答案中的 `[E<number>]` 必须对应 State 中真实 citation_id；
- 被引用 Evidence 必须为 accepted；
- citation_id 必须唯一；
- State 中 citation_id 必须与当前排序顺序一致，即 `E1...En`；
- 答案不得引用 Prompt accepted top-k 之外的 Evidence；
- rejected Evidence 的正文不得进入可选 Prompt 或最终规则降级答案；
- 被引用 Evidence 的 content 必须非空、source 必须有效；
- 无 accepted Evidence 时，不得使用“已确认根因”“可以确定”等正向强结论；
- “已确认事实”段存在时必须至少包含一个当前 Prompt 范围内的有效引用；
- “可能原因”段无引用时必须包含确定性词表中的不确定表达；
- “证据来源”段的 E 引用必须可解析；
- 明确文件未命中时，普通 `scan_project_tree` Evidence 不能被引用为该文件存在的证据。

实现仅使用正则、字符串规范化和 State 字段，不调用 LLM、embedding 或其他模型。

## 4. 最小模板一致性修正

首次接入 regression 后，缺失 `config.yaml` 和 `Dockerfile` 的两例触发校验：无 accepted Evidence 时，规则模板仍输出“已确认事实”标题，正文为“暂无可确认事实”。同时，校验器一度把“不能视为已确定根因”中的否定句误识别为强结论。

收口修正：

- 无 accepted Evidence 时，规则模板标题改为“证据状态”；
- 强结论词表去除过宽的“确定根因”，保留“已确认根因”“可以确定”“可以确认”等正向表达；
- 增加无 Evidence 规则降级答案测试。

该修改只修正现有规则降级模板与引用契约，不新增检索、过滤或排序功能，也没有让 validation 失败阻断生产回答。

## 5. 测试覆盖

validation pytest 覆盖：

- 正常引用通过；
- 引用不存在的 E 编号失败；
- 引用 rejected Evidence 失败；
- rejected Evidence 出现在 Prompt 中失败；
- 重复 citation_id 失败；
- top-k 外引用失败；
- 无 accepted Evidence 却使用确定性措辞失败；
- 明确文件未命中却引用目录扫描失败；
- 有 Evidence 和无 Evidence 的规则降级答案行为；
- ValidationResult 字段顺序和内容结构稳定。

最终相关测试：

```text
47 passed in 0.41s
```

最终全量 pytest：

```text
51 passed in 4.35s
```

## 6. 离线评测接入

`tests/eval_agent.py` 对每个完整工作流结果调用 validation，并将：

- `checks.citation_validation`
- `citation_validation`
- `metrics.citation_validation_rate`

写入评测报告。校验失败会使离线案例失败，但不会影响生产工作流生成答案。

最终结果：

| 评测 | 通过 | 总数 | 通过率 | citation validation |
|---|---:|---:|---:|---:|
| regression | 25 | 25 | 100% | 100% |
| challenge | 14 | 14 | 100% | 100% |

最新机器可读报告位于：

- `eval_results/eval_report_regression_latest.json`
- `eval_results/eval_report_challenge_latest.json`

## 7. diff 检查

执行 `git diff --check`，检查通过。Git 仅提示 Windows 工作区下部分文件未来可能从 LF 转换为 CRLF，不属于 diff 错误。

## 8. 明确未实施

- 未新增或修改检索；
- 未修改 RAG 底层实现；
- 未新增过滤或排序策略；
- 未引入语义蕴含模型；
- 未修改页面；
- 未开始多轮会话、checkpoint 或 V2.2。
