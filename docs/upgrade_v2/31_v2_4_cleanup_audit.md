# V2.4 项目目录与冗余文件审计

> 审计日期：2026-07-13。范围覆盖根目录、`src/`、`tests/`、`docs/`、`outputs/`、`eval_results/` 和 `data/`。本轮只生成建议，没有删除、移动或重命名任何文件。

## 1. 审计方法

- 枚举文件、大小、修改时间、Git 跟踪与 ignore 状态。
- 解析全部 `src/**/*.py`、`streamlit_app.py` 和 `tests/*.py` 的 Python AST import。
- 用全文检索补查动态/重导出引用、入口调用、测试数据和文档链接。
- 对 `outputs/`、`eval_results/` 计算 SHA-256，识别完全重复产物。
- 将 README 目录树逐项与真实路径核对。

“未被 import”不等于无用：CLI 入口、Streamlit 入口和脚本入口按执行方式判断；`__init__.py` 的公开重导出也纳入引用链。

## 2. 总览与结论

| 区域 | 结论 |
| --- | --- |
| 根目录 | 主入口、依赖和环境模板均在用；`.env`、虚拟环境和缓存属于本地文件且未被跟踪。空的 `.agents/` 由开发环境创建，删除前需确认 IDE/Agent 配置用途。 |
| `src/` | 未发现孤立的生产模块。V1 图已非默认，但其文件仍被 V2 复用，不能直接删除。`__pycache__` 可安全删除且已忽略。 |
| `tests/` | pytest 与离线评测均在用；`test_vector_rag_tool.py` 实际是无断言手工脚本，命名和位置会造成误解。测试缓存可安全删除。 |
| `docs/` | 新核心文档应保留；旧面试/简历/演示材料大量描述 V1 流程，且四张截图已无 README 引用，需要更新或归档确认。历史 `upgrade_v2/` 应作为审计轨迹保留。 |
| `outputs/` | 18 个非占位运行文件，共约 192 KB；均被 ignore。历史 JSONL、报告和 smoke 日志可按保留策略清理。 |
| `eval_results/` | 40 个非占位 JSON，共约 1.48 MB；均被 ignore。存在 timestamp 与 `latest` 完全相同的副本，适合只保留最新或正式基线。 |
| `data/` | 三份本地知识库 Markdown 均由 RAG 工具扫描，必须保留；被忽略的 Chroma 目录规则合理。 |

## 3. 分级清单

### 3.1 必须保留

| 文件/目录 | 依据 |
| --- | --- |
| `src/agent/service.py`、`src/graph/workflow.py`、`src/graph/v2_nodes.py` | CLI、Streamlit、评测和多项测试的当前主链。 |
| `src/core/`、`src/evidence/`、`src/models/`、`src/observability/`、`src/retrieval/`、`src/storage/`、`src/tools/` | 均有生产 import 或通过包重导出进入 V2 主链，并有测试覆盖。 |
| `src/main.py`、`streamlit_app.py` | 分别是 CLI 和 Streamlit 可执行入口；“无入站 import”不能用于判断 CLI 无用。 |
| `tests/eval_agent.py`、两份 cases JSON、断言式 `test_*.py` | README 公开命令、108 项 pytest 与 regression/challenge 数据来源。 |
| `data/knowledge_base/*.md` | `rag_search_tool.py` 会扫描该目录，三份内容均是运行数据。 |
| `README.md` 和五份 V2.4 核心文档 | 当前正式说明入口，README 有直接链接。 |
| `.env.example`、requirements 文件 | 安装和运行契约。真实 `.env` 不应纳入版本控制。 |
| `outputs/**/.gitkeep`、`eval_results/.gitkeep` | 在忽略运行产物的同时保留输出目录结构。 |

### 3.2 建议保留

| 文件/目录 | 理由与边界 |
| --- | --- |
| `docs/upgrade_v2/00...31` | 内容按时间点可能过时，但构成升级决策、兼容和验收轨迹，不应按当前事实误删。 |
| `src/graph/nodes.py` 和 `build_v1_workflow()` | 默认已不用 V1 图，但 `v2_nodes.py` 仍 import `TASK_*`、`extract_key_entities`、`plan_task`；`workflow.py` 也公开保留 `version="v1"` 回滚。应先解耦共享逻辑并确认回滚政策，之后才能讨论删除。 |
| `src/graph/state.py` 中兼容字段 | V1/V2、旧 checkpoint、Streamlit 和评测共享 State，不能仅因字段看似旧而删除。 |
| `docs/demo_script.md` | 可作为演示素材保留，但目前偏 V1 叙述，应标记 legacy 或更新后再长期保留。 |
| 最新 regression/challenge 结果或选定基线 | 对验收复盘有价值，但应明确“latest、本次正式基线、历史归档”三者策略，而不是无限累积。 |

### 3.3 可安全删除（本轮未执行）

| 候选 | 依据 |
| --- | --- |
| 所有 `__pycache__/`、`*.pyc`、`.pytest_cache/` | Python/pytest 可重建缓存；未被 Git 跟踪。`.pytest_cache` 自带局部 ignore，但可考虑在根 `.gitignore` 显式加入，意图更清楚。 |
| `outputs/streamlit_v2_3_acceptance.stdout.log`、`.stderr.log` | 一次性 smoke 运行日志，已被 `outputs/*` 忽略；正式结论已记录在升级验收文档。 |
| `eval_results/` 中完全重复的 `latest`/timestamp 副本之一 | SHA-256 确认三组完全相同：`all_20260614_220221` 与 `all_latest`、`challenge_20260713_120008` 与 `challenge_latest`、`regression_20260713_115849` 与 `regression_latest`。保留任一即可表达同一结果。 |
| 不再用于复盘的旧 `outputs/reports/report_*.md` 与 `agent_history.jsonl` | 都是可再生成、已 ignore 的本地运行数据；删除不会影响代码或测试。若承载人工案例证据，应先导出。 |
| 不作为验收基线的旧时间戳评测 JSON | 评测脚本可重建，且累计 40 个 JSON；删除不会影响评测输入或 Python import。 |

### 3.4 需要人工确认

| 候选 | 为什么不能自动判定 |
| --- | --- |
| `tests/test_vector_rag_tool.py` | 文件没有 `test_*` 函数或断言，pytest 只导入它；实际用途是带真实 Chroma 依赖的手工查询脚本。若仍用于人工 smoke 应保留但以后移至明确的 scripts/manual 区；若已被 executor/adapter 测试取代，可删除。 |
| `docs/images/*.png` | 四张图共约 540 KB，README 已不引用；截图日期早于 V2.2/V2.3 UI，极可能过期，但可能仍用于简历或演示材料。视觉内容和外部引用需人工确认。 |
| `docs/interview_technical_guide.md` | 约 65 KB，多处把 V1 `route_tools -> judge_context_enough -> rewrite_query` 写成当前流程，并称没有多轮、数据库或严格引用；当前代码与新架构文档不符。建议重写、明确标为 V1 历史材料或归档，不能继续作为当前技术说明。 |
| `docs/interview_notes.md`、`project_summary.md`、`resume_description.md`、`version_log.md` | 与 README/架构文档主题重复，且仍含“约 90%”等旧结果。它们可能是求职材料，不应仅因重复自动删除；应由维护者决定更新、归档或移出正式文档集。 |
| 空 `.agents/` | 当前仓库无文件引用且 Git 未跟踪，但可能属于 IDE/Agent 工作区约定；需确认开发工具是否依赖。 |

## 4. 重复代码与旧入口分析

### V1 代码

`build_workflow()` 默认使用 V2，但 `build_v1_workflow()` 与约 40 KB 的 `src/graph/nodes.py` 仍存在。它不是“可安全删除的废弃文件”：

1. `workflow.py` 顶层直接 import V1 节点；
2. `v2_nodes.py` 从 `nodes.py` 复用任务类型常量、`extract_key_entities` 和 `plan_task`；
3. README 明示 V1 是显式回滚路径；
4. 工具模块同时被 V1 节点和 V2 executor 使用。

建议未来先把共享分类/实体提取/计划逻辑移出 V1 文件，增加“V1 回滚是否仍受支持”的决策记录，再用测试证明删除安全。本轮不建议删除任何 V1 Python 文件。

### 旧/临时入口

- `src/main.py` 是真实 CLI，必须保留。
- `streamlit_app.py` 是真实 UI，必须保留。
- `tests/eval_agent.py` 是真实评测 CLI，必须保留。
- 唯一明显的脚本式遗留是 `tests/test_vector_rag_tool.py`；它不是 pytest 测试，需人工决定去留。

## 5. 文档与截图审计

当前事实来源应以 README、`architecture.md`、`workflow.md`、`evidence_pipeline.md`、`multiturn_sessions.md` 和 `observability.md` 为主。

旧求职/演示材料存在两类冗余：

- 主题重复：项目定位、架构、启动、评测在多个文件反复描述；
- 内容失真：尤其 `interview_technical_guide.md` 仍以 V1 图为主，并出现“没有真正多轮”“没有数据库”“没有严格 citation”等已过期描述。

四张 `docs/images/*.png` 在 README 和其他正式文档中均未找到引用；结合 2026-06-14 的时间戳，它们早于当前 session/observability 页面。是否被仓库外材料使用无法通过本地引用确认，因此归为人工确认，而非安全删除。

## 6. 运行产物与 `.gitignore`

现有规则已覆盖：`.env`、虚拟环境、`outputs/*`、`eval_results/*`、`__pycache__/`、`*.pyc`、Chroma 数据、IDE 和系统文件。运行产物当前均未被 Git 跟踪。

建议后续显式补充：

```gitignore
.pytest_cache/
*.log
```

其中 `*.log` 当前已被 `outputs/*` 间接覆盖；显式规则可防止日志以后出现在其他目录。是否忽略 `.agents/` 需先确认工具用途，不建议直接加入。

## 7. README 目录结构核对

README 列出的 `src/` 十个子包、`data/knowledge_base/`、`docs/`、`tests/`、`outputs/`、`eval_results/`、`streamlit_app.py` 和两个 requirements 文件均真实存在，职责描述与当前代码一致。

README 是“主要结构”而非完整文件树，未列 `.env.example`、根包文件、缓存、图片和各输出子目录不构成错误。唯一可选改进是未来在树中补列 `.env.example`，但本审计不修改 README。

## 8. 建议清理顺序

1. 先清本地缓存与一次性 smoke 日志，无行为风险。
2. 为评测产物制定保留策略，只留 latest、正式基线或少量里程碑。
3. 人工确认无断言的 vector RAG 手工脚本是否仍有使用者。
4. 更新/归档失真的 V1 面试材料，并确认旧截图的仓库外用途。
5. 最后才评估 V1 graph：先解耦 V2 对 `nodes.py` 的复用，禁止直接删文件。

## 9. 审计边界

本报告没有删除、移动、重命名或修改任何被审计文件，也没有把“没有静态 import”直接等同于未使用。仓库外引用、个人演示用途和 V1 回滚承诺需要维护者确认。
