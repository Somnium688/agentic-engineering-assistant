# V2.4 原子 Evidence 优化日志

日期：2026-07-13

## 范围

本轮只优化项目代码搜索、文件读取和目录扫描结果到 Evidence 的适配方式。未修改 Streamlit 展示、向量检索实现、向量性能或工具超时。

## 问题与修复

此前 V2 执行节点只为本地/向量 RAG 使用专用 Evidence adapter。`search_code_files` 和 `read_text_file` 等项目工具的完整输出会被包装成单条 Evidence；当一次搜索命中多个文件时，相同的跨文件正文还会被复制给多个 source，导致 source、locator 和 content 无法一一对应。

本轮增加统一的 `tool_result_to_evidence`：

- `search_code_files`：解析每条 `path:line:content` 命中；同一文件连续行可合并为一个片段，不同文件永不合并；
- `read_text_file`：单次只保留工具返回的单一文件 source，以最多 40 行的连续块生成 `line` 或 `lines:start-end` locator；
- `scan_project_tree`：生成带 `root` locator 的辅助 Evidence，只保留目录结构，最多 120 行，不携带文件正文；
- 本地知识库和向量知识库继续使用原有 adapter，RAG 兼容入口保持可用。

项目原子 Evidence 带有 `atomic_project_fragment` metadata。去重阶段检测到该标记时，不会因两个不同文件拥有相同文本而跨 source 合并；非项目原子 Evidence 的既有跨来源去重契约保持不变。后续仍完整经过 normalize、filter、rank、citation assignment 和 citation validation。

## 默认搜索排除

`search_code_files` 默认排除：

- `.git`
- `.venv`
- `.pytest_cache`
- `__pycache__`
- `chroma_db`
- `outputs`
- `eval_results`
- `docs/upgrade_v2`

因此历史升级日志、运行产物、评测产物和环境依赖不会进入代码搜索 Evidence。

## 测试覆盖

新增 `tests/test_atomic_project_evidence.py`，覆盖：

- 多文件搜索拆分为多条 Evidence；
- source、locator、content 一一对应；
- 同文件相邻命中合并；
- 不同文件不跨 source 合并，包括内容完全相同的情况；
- 文件读取按可定位行块拆分且不跨文件；
- 历史升级文档、outputs、eval_results、.venv 和 .git 默认排除；
- 原子 Evidence 经过过滤、排序后 citation validation 仍通过。

## 验证结果

- 相关 pytest：`54 passed`
- 全量 pytest：`115 passed`
- regression：`25/25`，通过率 `100%`
- challenge：`14/14`，通过率 `100%`
- regression/challenge citation validation rate：`100%`
- `git diff --check`：通过
