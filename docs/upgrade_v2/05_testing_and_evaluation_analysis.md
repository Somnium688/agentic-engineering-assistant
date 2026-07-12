# 测试与评测体系审计

## 1. 当前测试资产

| 文件 | 类型 | 内容 |
|---|---|---|
| `tests/eval_cases.json` | Agent 回归集 | 25 个分类、工具、文件、答案关键词用例 |
| `tests/challenge_cases.json` | Agent 挑战集 | 14 个模糊问题、缺失配置、向量检索用例 |
| `tests/eval_agent.py` | 自定义集成/评测脚本 | 编译完整图，逐例 invoke，输出 JSON 报告 |
| `tests/test_vector_rag_tool.py` | 手工诊断脚本 | 定义 `main()` 调用向量检索；不是 pytest 测试函数 |
| `eval_results/*.json` | 历史结果 | 最新报告记录回归 25/25、挑战 14/14 |

## 2. 运行命令

```powershell
pip install -r requirements.txt
pip install -r requirements-dev.txt
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
python -m tests.eval_agent --mode all
python -m tests.test_vector_rag_tool
pytest -q
```

审计时 `python -m compileall -q src streamlit_app.py tests` 通过。当前 `.venv` 未安装 pytest，因此 `pytest -q` 实际失败为 `No module named pytest`；安装开发依赖后的结果未确认。

## 3. 覆盖能力矩阵

| 检查项 | 当前状态 |
|---|---|
| 单元测试 | 基本没有；无 pytest test 函数覆盖核心工具/节点 |
| 集成测试 | 有；`eval_agent.py` 执行完整工作流 |
| Agent 测试集 | 有，回归 + 挑战 |
| 工具选择 | 有，但只要求预期工具中至少一个命中 |
| 工具参数 | 未测试 |
| 完整工作流路径/顺序 | 未严格测试 |
| 多轮追问 | 未测试，功能也未实现 |
| 检索证据 | 仅检查命中文件/向量工具，未检查片段相关性和引用 |
| 最终诊断正确性 | 仅关键词命中，不足以证明正确性 |
| 异常恢复 | 未系统测试 |
| 响应时间 | 未统计 |
| LLM 调用次数 | 未统计 |
| 工具调用次数 | 保存 history，但评测不形成次数指标 |
| 无限循环防护 | 代码有 `max_retry`；缺少边界测试和图级上限测试 |
| 可重复脚本 | 有，但依赖真实本地文件、外部 Chroma/模型/LLM 环境 |

## 4. 当前评测能证明什么

最新报告的 100% 表示当前输出满足预设的任务类型、布尔状态、至少一个工具、文件片段和答案关键词断言。它不能证明：根因正确、证据充分、引用准确、工具参数正确、无幻觉、异常可恢复或性能达标。测试集与规则代码使用相同术语，存在“对固定规则过拟合”的风险。

## 5. V2 建议指标

### 工作流指标

- 分类准确率、澄清需求准确率
- 节点路径 exact match、禁止路径率
- 平均/最大节点数、重试次数、循环终止率
- 调查计划完成率和无效工具调用率

### 工具指标

- 工具选择 precision/recall、参数有效率
- 成功/空结果/失败/超时率
- 每工具 P50/P95 耗时、调用次数
- 文件路径安全与截断正确性

### RAG 指标

- Recall@K、Precision@K、MRR/nDCG
- 证据采用率、来源覆盖率、重复率
- citation precision/recall、结论支持率、冲突发现率

### 诊断与回答指标

- 根因 Top-1/Top-3 命中率
- 建议步骤可执行率、危险建议率
- 证据不足时拒答/追问准确率
- 人工评分：正确性、完整性、可验证性、清晰度

### 性能与成本

- 端到端 P50/P95、LLM 首 token/总耗时
- LLM/embedding 调用次数、token 和估算成本
- 冷启动与缓存命中率

## 6. 建议测试分层

1. 纯函数单元测试：分类、实体提取、路由、充分性、查询改写。
2. 工具契约测试：临时目录、空文件、编码、越界、截断和异常。
3. 图路径测试：mock 工具/LLM，严格断言节点序列和预算。
4. RAG 离线评测：固定小型 corpus 和 gold evidence。
5. 端到端回归：保留现有 39 例并增加多轮、失败、冲突和高风险案例。
