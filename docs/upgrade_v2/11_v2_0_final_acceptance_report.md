# V2.0 CLI 与 Streamlit 最终 Smoke 验收报告

> 验收日期：2026-07-12。范围仅包括 CLI、Streamlit 和 5 个指定场景的人工 smoke；未新增功能、未修改底层 RAG、未运行 regression/challenge。

## 1. 验收结论

**通过。** CLI 和 Streamlit 均可启动并调用 V2 工作流；追问、调查计划、工具状态、证据、答案以及历史/报告写入均可用。验收过程中发现并修复两个阻塞性缺陷：项目功能/架构问题被错误追问，以及同秒报告文件覆盖。

## 2. CLI Smoke

执行：

```powershell
'设备坏了怎么办' | .\.venv\Scripts\python.exe -m src.main
```

结果：

- 退出码：0；
- 正确分类为通用工程问题；
- 未执行项目扫描或 RAG；
- 明确追问设备/软件类型、具体现象/错误、复现步骤和环境；
- `outputs/history/agent_history.jsonl` 文件长度增长；
- Markdown 报告成功写入 `outputs/reports/`。

CLI 启动标题仍显示 `V1.3.1`，属于版本展示未同步，不影响 V2 工作流执行；本次禁止顺手美化，因此未修改。

## 3. 五个指定案例

| 问题 | 追问 | 计划/工具 | 证据与充分性 | 答案/历史 | 结论 |
|---|---|---|---|---|---|
| `ModuleNotFoundError: No module named dotenv` | 否 | 3 步；3 个工具均 success | 17 条 accepted；`context_enough=True` | 生成答案并保存历史/报告 | 通过 |
| `设备坏了怎么办` | 是 | 0 步；无工具调用 | 0 证据；`context_enough=False` | 明确列出 3 项待补充信息并保存 | 通过 |
| `当前项目的 Docker 配置可能有问题` | 否，先基于项目调查 | 3 步；success/empty/failed 均被结构化记录 | 1 条 accepted；未发现配置，`context_enough=False` | 谨慎回答并记录缺失 Docker/Compose 证据 | 通过 |
| `当前项目的主要功能和架构` | 否 | 3 步；success/success/failed | 2 条项目证据；生成回答 | 历史和报告成功保存 | 通过（修复后） |
| `检查不存在的 docker-compose.yml` | 否 | 3 步；success/empty/failed | 1 条 accepted；明确缺失实体，`context_enough=False` | 未把工具错误当事实，谨慎回答并保存 | 通过 |

向量工具在部分场景返回 failed，是当前本地 Chroma/外部资料环境的真实状态；失败被保存在 `tool_results/errors`，没有转成 accepted Evidence，且不阻断安全回答。

## 4. Streamlit Smoke

使用 `streamlit.testing.v1.AppTest` 进行无浏览器 smoke：

1. 加载 `streamlit_app.py`；
2. 确认 1 个问题文本框和 3 个按钮可创建；
3. 输入并提交“设备坏了怎么办”；
4. 检查页面异常、追问文本、V2 展示区和历史增长。

结果：

- 初始加载异常：0；
- 提交后异常：0；
- 页面 error：0；
- 正确显示“当前信息不足/请补充”的追问答案；
- 历史 JSONL 增长；
- 以下 V2 expander 均存在：
  - `V2 调查计划`
  - `V2 结构化证据`
  - `V2 工具执行状态`
  - `V2 信息完整性`
- 页面生成对应 JSON 展示。

控制台出现 `missing ScriptRunContext` 警告，这是 Streamlit AppTest/bare mode 的已知运行方式提示；`at.exception` 和页面错误均为空，不视为应用 bug。

## 5. 历史与报告核对

对最近 8 条 smoke 记录检查：

- 均包含 `schema_version`、`run_id`、`investigation_plan`、`evidence`、`tool_results`、`needs_clarification` 和 `final_answer`；
- 所有记录中的 `report_path` 均存在；
- 旧记录仍可由页面读取。

同一个 State 被验收脚本故意连续保存两次时会复用同一 `run_id`，这是同一运行对象的合理表现，不是 run ID 生成冲突。

## 6. 阻塞性缺陷与修复

### 6.1 功能/架构问题被误追问

表现：“当前项目的主要功能和架构”被当作缺少设备故障信息，直接追问且不调查。

修复：仅在 `src/graph/v2_nodes.py:check_information` 的可调查意图中加入“项目功能、主要功能、架构”。修复后生成 3 步计划、2 条项目证据和最终答案。

### 6.2 同秒报告覆盖

表现：`_now_timestamp()` 只有秒级精度；连续保存会产生相同 `report_YYYYMMDD_HHMMSS.md`，后一个报告覆盖前一个，历史记录指向同一路径。

修复：`src/utils/history_manager.py:_now_timestamp` 增加微秒。连续保存复测得到两个不同路径：

```text
report_20260712_205816_993065.md
report_20260712_205816_995064.md
```

未迁移或删除修复前的旧历史/报告。

## 7. 修改范围

仅修改：

- `src/graph/v2_nodes.py`：补充项目功能/架构可调查意图；
- `src/utils/history_manager.py`：报告/历史时间戳增加微秒；
- 新增本验收报告。

未修改页面、底层 RAG、工具架构或工作流拓扑；未新增产品功能。

## 8. 已知非阻塞项

- CLI 标题仍为 V1.3.1，后续文档/版本收口阶段再处理。
- 本地向量库不可用时部分工具为 failed，但错误隔离和降级符合 V2.0 设计。
- 本阶段不验证真实浏览器视觉布局；AppTest 已验证脚本加载、交互、组件和状态写入。

综合以上结果，V2.0 的 CLI 与 Streamlit smoke 验收通过。
