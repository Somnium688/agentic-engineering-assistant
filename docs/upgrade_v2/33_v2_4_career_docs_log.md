# V2.4 求职与面试文档更新日志

> 实施日期：2026-07-13。本轮只修改求职、面试和演示文档，不修改代码、测试、配置或页面。

## 逐份判断与处理

| 文件 | 用途 | 更新前判断 | 本次处理 |
| --- | --- | --- | --- |
| `interview_technical_guide.md` | 深度技术面试讲解 | 高度过时，以 V1 route/rewrite 为主，缺失 Evidence、多轮、SQLite 和 Trace | 按“是什么、问题、设计、实现、面试问答、限制”重写 |
| `interview_notes.md` | 面试快速复习 | 用途有效，但停留在旧 State/工具路由与约 90% 口径 | 更新为 11 个当前高频问答 |
| `project_summary.md` | 项目汇报摘要 | 流程、亮点和验证结果过时 | 更新为 V2.3/V2.4 当前能力与边界 |
| `resume_description.md` | 简历与口述素材 | 描述冗长且缺少多轮、Evidence、可观测性 | 精简为项目描述、四条要点和短口述版 |
| `version_log.md` | 求职场景版本演进 | 只到 V1.4，当前版本缺失 | 重写为 V1 原型到 V2.4 的阶段摘要 |
| `demo_script.md` | 面试现场演示 | 仍演示 V1 字段和旧页面历史 | 更新为结构化诊断、Evidence、多轮恢复、Trace、评测的 5 分钟脚本 |

## 统一事实

- 当前应用版本为 2.3.0。
- 默认主链是 LangGraph V2 结构化诊断工作流，不是 V1 `route_tools/rewrite_query`。
- Investigation Plan 经统一 executor 产生 ToolResult；EvidenceItem 进入去重、过滤、排序、top-k 与 citation validation。
- 项目已有跨请求多轮 Session State、SQLite checkpoint 和 Streamlit 手动恢复。
- TraceEvent、RunMetrics、SessionMetrics 已实现并进入页面/评测。
- 当前记录为 pytest 108 passed、regression 25/25、challenge 14/14；没有将其表述为生产准确率。

## 表述边界

所有材料均明确：FastAPI、Docker、LangSmith、OpenTelemetry、分布式数据库、实时流式 Trace、语义蕴含模型和自动恢复上次会话当前未实现。

## 检查

- 检索并修正“没有真正多轮”“没有数据库/持久化”“没有严格引用”“约 90%”“V1.3.1”等过时当前态表述。
- 保留所有原文件；未删除截图、V1 代码或历史升级记录。
- 最终执行 `git diff --check`。

本任务完成后停止，不处理截图、不删除 V1 代码、不进行最终验收。
