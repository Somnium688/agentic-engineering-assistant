# V2.2 最终验收报告

> 验收日期：2026-07-13。结论：V2.2 正式通过。本阶段未进入 V2.3。

## 1. 验收结论

V2.2 的 session state、多轮继续、SQLite checkpoint、Streamlit 恢复与专项评测均已完成。正式门槛全部满足：全量 pytest 通过，两套离线评测无回归，三轮以上会话、刷新恢复后继续、隔离删除、跨轮 citation validation 和异常降级均通过，未发现已知工作流崩溃。

## 2. 最终结果

| 验收项 | 结果 | 证据 |
|---|---:|---|
| compileall | 通过 | `src`、`streamlit_app.py`、`tests` 无编译错误 |
| 全量 pytest | 通过 | 82 passed |
| 多轮专项测试 | 通过 | 三至五轮、恢复、run 链、Evidence、异常场景 |
| Streamlit 专项交互 | 通过 | 8 项 UI/多轮组合测试 |
| regression | 通过 | 25/25，100% |
| challenge | 通过 | 14/14，100% |
| citation validation | 通过 | regression/challenge 100%；跨轮专项 `valid=True` |
| SQLite 恢复 | 通过 | 三轮保存、刷新式重载、第四轮继续 |
| 会话隔离与删除 | 通过 | 删除一个 session 不影响另一个及旧历史文件 |
| Streamlit 真实启动 | 通过 | headless 服务健康端点返回 `ok` |
| `git diff --check` | 通过 | 无空白错误 |

## 3. 多轮状态验收

- `session_id` 全链稳定，`turn_index` 连续增长。
- `previous_run_id` 正确连接上一轮成功 run。
- pending 在用户回答后清除，后续轮次不会重新显示已回答的同一 pending。
- messages 每轮追加 user/assistant，SQLite 恢复后完整。
- symptoms、environment、facts、actions 和 eliminated causes 通过显式工作流输出持续保留。

## 4. Evidence 验收

- 旧 Evidence 跨轮保留，新 Evidence 追加。
- 每轮重新去重、过滤、排序并生成连续 citation ID。
- rejected 工具失败证据不会进入新回答。
- 最终回答的 citations 可解析、指向 accepted Evidence 且位于允许的 top-k。

## 5. SQLite、隔离与异常验收

- 页面刷新不自动恢复，但 SQLite 列表可重新选择并继续原 session。
- 两个 session 的 messages、Evidence 和累计字段互不串联。
- SQLite 删除不删除 JSONL 和 Markdown 报告。
- session 缺失、损坏数据库、高版本 schema 和恢复后工作流失败均产生明确异常。
- session 保存失败采用 recoverable error 降级，已完成诊断结果不丢失。
- 恢复后的工作流失败不会覆盖上一份成功 checkpoint，也不会产生假会话。

## 6. Streamlit 验收说明

真实 Streamlit 进程已启动并通过健康检查。完整交互序列由 AppTest 执行：三轮交互、模拟刷新、恢复、第四轮、第二会话、删除第一会话并确认第二会话正常。

受当前无可见浏览器控制能力限制，本次未执行真人鼠标点击式视觉验收；因此不对字体、浏览器尺寸或视觉细节作额外结论。该限制不影响页面状态机、SQLite 调用和组件交互的自动化验收结果。

## 7. 已知限制

- 页面不自动恢复刷新前的会话，需要用户从最近会话列表选择；这是 V2.2 明确设计。
- 外部 LLM/检索后端仍可能失败；现有规则降级和错误记录负责避免伪造结果。
- `confirmed_facts`、`user_actions`、`eliminated_causes` 的语义提取属于工作流职责，session service 只合并明确字段，不做自然语言猜测。
- SQLite 当前面向本地单机 session checkpoint，不是多用户分布式会话系统。
- 现有 regression 25 例、challenge 14 例和确定性专项套件不能覆盖所有真实设备故障表达。

## 8. 是否进入 V2.3

建议进入 V2.3：V2.2 的正式验收门槛均已满足，没有阻塞性缺陷。但本任务到此停止，不实施任何 V2.3 内容。
