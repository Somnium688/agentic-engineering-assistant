# V2.0～V2.4 渐进升级路线

## 总体原则

保留当前可运行主链和工具，用兼容字段、适配器和新增节点逐步替换字符串型数据流；每个版本均要求旧回归集可运行，并新增该阶段验收用例。避免一次性重写 `nodes.py` 或替换全部 RAG。

## V2.0：诊断工作流重构

**目标**：把“分类—检索—回答”升级为“分类—信息检查—调查计划—执行—证据评估—回答”。

**解决**：State 缺少领域模型、节点职责混杂、错误字符串化、无计划和风险检查。

**新增功能**：结构化 Evidence/ToolResult/Error；症状、环境、假设、计划字段；`check_information`、`build_investigation_plan`、`evaluate_evidence`、`risk_check` 节点；统一 service/init。

**修改**：`state.py`、`nodes.py`、`workflow.py`、各入口、工具适配层、测试。

**新增**：`src/agent/service.py`、`src/models/diagnosis.py`、`src/tools/models.py`、节点/工具测试。

**验收**：旧 39 例可运行；新路径测试覆盖信息充分/不足、工具失败、达到预算；证据不足不会直接给确定根因。

**风险/影响**：State 与路径变化影响三个入口和评测断言。采用旧字段兼容和 feature flag 可降低影响。会影响内部实现，但应保持用户可运行版本。

## V2.1：工具与 RAG 深度融合

**目标**：让工具与检索围绕候选假设收集可引用证据。

**解决**：拼接文本、top-k 全接收、无过滤/重排/一致性判断。

**新增功能**：工具 schema、稀疏+向量融合、metadata filter、阈值、rerank、证据去重、citation、支持/反驳映射。

**修改**：五个工具、RAG 节点、证据评估、答案节点和 UI 来源展示。

**新增**：`src/retrieval/`、`src/evidence/`、固定 RAG 测试 corpus。

**验收**：离线 Recall@K、citation precision 和结论支持率达到预设门槛；空/低相关召回触发追问或谨慎回答。

**风险/影响**：阈值会改变现有命中和答案；Chroma score 方向需确认。可能降低旧关键词测试通过率，应先双写新旧结果。

## V2.2：多轮排障和状态管理

**目标**：会话可追问、暂停、恢复，持续更新假设和已执行步骤。

**解决**：每次提交新 State、历史无法续接、无用户反馈闭环。

**新增功能**：messages、session/thread ID、LangGraph checkpointer、主动追问、用户执行结果节点、会话恢复。

**修改**：State、workflow、service、history manager、Streamlit。

**新增**：checkpoint/storage 模块、会话迁移与多轮测试。

**验收**：刷新后恢复同一会话；三轮排障不会丢失已排除原因；不同会话隔离。

**风险/影响**：状态 schema 迁移、并发和隐私。会明显改变 UI/存储，但可保留旧历史只读。

## V2.3：评测与可观测性

**目标**：用数据证明升级有效并定位失败。

**解决**：仅关键词断言，无耗时、调用、成本、检索和异常指标。

**新增功能**：结构化 run trace、节点/工具/LLM metrics、离线 RAG 评测、人工评分、CI quality gate。

**修改**：service、工具包装、LLM client、评测脚本。

**新增**：`src/observability/`、pytest suites、gold datasets、CI workflow。

**验收**：每个 run 有唯一 ID 和完整事件；报告包含路径、耗时、调用、成本和质量；CI 可重复运行离线核心测试。

**风险/影响**：追踪数据量和敏感信息。对功能影响较低，但需脱敏和采样。

## V2.4：页面、文档和最终工程化

**目标**：完成用户体验、部署接口和工程交付。

**解决**：单文件 UI 耦合、无实时进度/API/Docker、配置与文档分散。

**新增功能**：聊天式会话、流式事件、引用跳转、置信度/风险/计划面板；可选 FastAPI；Docker/健康检查；配置校验与正式运维文档。

**修改**：Streamlit、README、配置、历史展示。

**新增**：API 层、Dockerfile（需要时再加）、部署和迁移文档。

**验收**：CLI/UI/API 共用 service；容器健康检查通过；新环境按 README 可复现启动；关键错误有可操作提示。

**风险/影响**：部署差异、同步/异步边界、并发存储。会影响入口，但不应改变诊断语义。
