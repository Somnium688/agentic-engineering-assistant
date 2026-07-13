# V2.4 意图分类与主动澄清修复日志

日期：2026-07-13

## 修复范围

本轮只调整问题分类、信息完整性判断、调查计划和对应测试。未修改 Streamlit 页面样式、Evidence 粒度、向量检索性能或相关配置。

## 行为修复

### 模糊启动故障

“我的项目启动失败了，帮我排查”这类没有调查锚点的运行时故障仍分类为“项目启动问题”，但任务分类不再自动代表信息充分。缺少实际启动命令、完整错误或 Traceback、运行环境和执行目录时，工作流直接进入 `ask_clarification`：

- `context_enough=False`；
- `confidence=0.1`；
- `investigation_plan`、`tool_history` 和 `tool_results` 保持为空；
- 不执行项目扫描、本地/向量 RAG 或 LLM 根因分析。

已有明确命令、错误、环境、目录或显式项目文件的启动问题仍可使用该锚点继续调查。明确的 `ModuleNotFoundError` 优先分类为依赖安装问题并直接调查。

### 项目架构与模块职责

针对“V2 工作流、Evidence pipeline 和 SQLite 会话恢复分别由哪些模块负责”的查询，分类固定为“代码结构解释”，不再落入依赖安装或通用调查。专用计划定向访问：

1. `src/graph/workflow.py`
2. `src/graph/v2_nodes.py`
3. `src/evidence/`
4. `src/storage/session_store.py`
5. `src/agent/service.py`
6. `docs/workflow.md`
7. `docs/evidence_pipeline.md`
8. `docs/multiturn_sessions.md`

该计划不读取 `requirements.txt`，也不以全局 import 搜索作为主要步骤。其他已有代码结构问题继续使用原计划，避免改变既有行为。

## 测试覆盖

新增或强化的 pytest 覆盖：

- 模糊启动问题主动追问，并通过 monkeypatch 保证工具和 LLM 均未调用；
- 明确 `ModuleNotFoundError` 分类为依赖问题且无需追问；
- V2/Evidence/SQLite 查询分类为代码结构解释；
- 专用调查计划包含目标源码和正式文档，且不包含 `requirements.txt` 或 import 搜索。

`challenge_001_fuzzy_startup` 的 gold expectation 已同步为 V2.4 新行为：`context_enough=false`、零工具、零匹配文件，并检查澄清答案包含启动命令、错误信息、运行环境和目录。

## 验证结果

- 相关 pytest：`16 passed`
- 全量 pytest：`110 passed`
- regression：`25/25`，通过率 `100%`
- challenge：`14/14`，通过率 `100%`
- `git diff --check`：通过
