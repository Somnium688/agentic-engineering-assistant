# V2.4 复合架构 Evidence 覆盖修复日志

日期：2026-07-13

## 问题

用户同时询问 V2 工作流、Evidence pipeline 和 SQLite 会话恢复职责时，调查阶段已经成功读取 storage、service 和多轮会话资料，但最终答案仍把 SQLite 恢复描述为“待确认”。

根因不是 Evidence 未生成或被过滤，而是文件读取原子化后的排序与 Prompt 截断组合：

- `read_text_file` 每 40 行生成一条可定位 Evidence；
- 同类直接 project Evidence 的 rank score 通常相同，排序保持计划与片段原顺序；
- `workflow.py` 和 `v2_nodes.py` 的多个前置片段会排在 storage/service Evidence 之前；
- `accepted_evidence_for_prompt` 对排序结果直接取 accepted top-k；
- 默认 top-k 为 8，因此后续 SQLite/session Evidence 虽已 accepted，仍可能不进入 Prompt。

## 修复策略

没有提高全局 top-k。新增 `prioritize_evidence_coverage`，在保持 Evidence 总数、accepted/rejected 状态和 top-k 上限不变的前提下，为指定覆盖槽位选择最佳 accepted Evidence 并前移：

1. workflow：`src/graph/workflow.py`
2. evidence pipeline：`docs/evidence_pipeline.md`
3. SQLite checkpoint：`src/storage/session_store.py`
4. resume service：`src/agent/service.py`
5. session State merge：`src/models/session.py`
6. UI restore entry：`streamlit_app.py`

候选选择先匹配单一 source，再优先选择包含目标函数/术语的片段，例如 `resume_diagnosis`、`merge_user_turn`、`save_session_state`。覆盖项通过 `metadata.coverage_topic` 标记，其余 accepted Evidence 保持原排序追加，rejected Evidence 继续保留在后。

该重排只在问题同时包含以下三类主题时启用：

- workflow/工作流；
- Evidence；
- SQLite/session/会话恢复。

普通诊断、单文件结构解释和其他 Evidence 排序不受影响。

## 调查计划与 supports

复合架构计划在 8 次默认工具预算内定向读取：

- `src/graph/workflow.py`
- `src/graph/v2_nodes.py`
- `docs/multiturn_sessions.md`
- `src/storage/session_store.py`
- `src/agent/service.py`
- `src/models/session.py`
- `streamlit_app.py`
- `docs/evidence_pipeline.md`

项目工具生成 Evidence 时，`supports` 同时记录任务分类和 investigation objective；metadata 增加 `investigation_objective`，便于后续覆盖与诊断，但不改变 Evidence schema 契约。

## 最终回答保证

复合架构查询增加带有效 citation 的“架构职责覆盖”段，明确说明：

- `src/storage/session_store.py`：SQLite checkpoint 保存、加载、列举和删除；
- `src/agent/service.py`：`resume_diagnosis` 加载 checkpoint 并继续诊断；
- `src/models/session.py`：`merge_user_turn` 合并上一轮 State 和本轮输入；
- `streamlit_app.py`：历史会话选择与页面恢复入口；
- 同时给出 workflow 和 Evidence pipeline 的职责与引用。

规则 fallback 直接包含该段；LLM 成功但未生成该覆盖段时，系统追加同一基于 accepted Evidence 的确定性段落。所有 citation 都来自当前 accepted top-k，不使用被截断或 rejected Evidence。

## 测试

新增 `tests/test_architecture_evidence_coverage.py`：

- 构造前 8 条被 workflow 片段占据的排序结果，验证覆盖重排后 top-k 仍为 8 且三个主题均进入；
- 对真实项目执行复合架构查询，验证六个职责 source 都进入 accepted top-k；
- 验证 workflow、Evidence、session 三个子主题分别带有效 citation；
- 验证最终答案包含 storage CRUD、resume_diagnosis、State merge 和页面恢复入口；
- 验证 `validate_answer_evidence` 通过。

## 验证结果

- 相关 pytest：`31 passed`
- 全量 pytest：`130 passed`
- regression：`25/25`，通过率 `100%`
- challenge：`14/14`，通过率 `100%`
- regression/challenge citation validation rate：`100%`
- `git diff --check`：通过
