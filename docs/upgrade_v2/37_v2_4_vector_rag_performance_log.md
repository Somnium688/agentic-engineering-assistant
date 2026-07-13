# V2.4 Vector RAG 性能优化日志

日期：2026-07-13

## 范围

本轮只调整 vector RAG 的调用策略、调用前健康检查、进程内缓存、超时降级及相关 Trace/metrics。未修改 Streamlit 展示、Evidence 粒度、Evidence adapter、最终回答格式或启动最终验收。

## 调用策略

- 代码结构问题继续使用定向项目文件计划，不加入 vector RAG。
- 项目 README/文档问答只读取项目文档，不再无条件追加 vector RAG。
- 通用调查中的 vector 步骤在执行前重新判断：
  - 明确源码/配置文件或任务不需要外部知识时，以 `task_does_not_require_external_knowledge` 跳过；
  - 已取得非目录树的 project Evidence 时，以 `sufficient_project_evidence` 跳过；
  - 外部工程知识、操作规范、行业资料、仿真、Wi-Fi、SBX/SB3500、receiver、外部 RAG/Chroma 等查询仍调用 vector RAG；
  - 项目目录扫描只视为辅助 Evidence，不会单独触发“项目证据充分”。

跳过仍产生标准 `ToolResult(status=skipped)` 和 tool Trace，Investigation Step 的 `result_summary` 保存稳定原因码。执行预算不计入 skipped 调用。

## 健康检查与快速降级

vector 工具按以下顺序检查后端：

1. 在主线程快速检查候选 `persist_dir` 是否存在且为目录；
2. 加载 Chroma client 并列出/选择 collection，确认 collection 可打开且有可用记录；
3. 校验本地 embedding 模型配置并加载 embedding；
4. 初始化或复用 vectorstore/collection；
5. 只有上述检查均成功才执行 similarity search。

目录不存在立即返回 `backend_unavailable`。collection、模型、vectorstore 或查询失败均返回 recoverable `ErrorInfo`，不影响已取得的 project Evidence。

## 缓存

以下对象按配置键在进程内使用 `lru_cache` 复用：

- embedding 模型：model ref；
- Chroma client：persist directory；
- collection 诊断：persist directory；
- Chroma vectorstore/collection：persist directory、collection name、model ref。

相同配置的连续调用不会重复初始化模型、client 或 vectorstore。

## 超时

- 默认超时：`12.0` 秒，位于 `src/core/config.py`；
- 可通过工具参数 `timeout_seconds` 或环境变量 `VECTOR_RAG_TIMEOUT_SECONDS` 覆盖；
- 健康检查和实际检索共享同一个总超时预算；
- 主工作流只对 future 做有界等待，超时立即返回 recoverable `timeout` ToolResult；
- 不使用 `os._exit`、signal 强杀或终止整个 Python 进程的方式。

底层第三方调用若已经开始且不支持协作取消，超时 future 会尝试取消并允许后台任务自行结束，但主工作流不会继续等待它。

## Trace 与 Metrics

- 策略跳过记录 `tool/skipped`，metadata/output 中包含 skip reason；
- 后端不可用和 timeout 记录 `tool/failed` 及 recoverable ErrorInfo；
- 现有聚合器正确累计 `tool_skipped_count`、`tool_failed_count`、`status_counts` 和 `error_count`；
- vector failed/skipped 不生成 Vector Evidence，项目 Evidence 继续走原有 filtering、ranking 和 citation validation。

## 测试与性能 Smoke

新增 `tests/test_vector_rag_performance.py`，覆盖：

- 结构问题无 vector 计划；
- 明确文件任务跳过 vector backend；
- project Evidence 充分时跳过；
- 外部知识问题仍调用；
- persist directory 缺失时快速失败；
- embedding、client、vectorstore 初始化缓存复用；
- timeout 安全降级；
- vector 失败不丢弃项目证据；
- skipped/failed/timeout Trace 与 metrics；
- 架构路径与模拟慢 vector 调用的轻量相对性能 smoke。

性能 smoke 本机真实记录：测试 call 阶段 `0.06s`，完整单用例 `1 passed in 0.38s`。测试只比较同一进程中的相对耗时，不设置依赖机器性能的严格绝对门槛。

## 验证结果

- 相关 pytest：`43 passed`
- 全量 pytest：`125 passed`
- regression：`25/25`，通过率 `100%`
- challenge：`14/14`，通过率 `100%`
- regression/challenge citation validation rate：`100%`
- `git diff --check`：通过
