# V2.4 配置与版本统一实施日志

> 实施日期：2026-07-13。范围仅限 V2.4 第一个小任务；未修改 README、诊断流程、RAG、Evidence、会话行为或页面布局。

## 统一结果

- `src/core/version.py` 成为版本唯一来源：应用版本 `2.3.0`、State schema `2.3`、评测报告 schema `2.3` 分别命名，互不代用。
- `src/core/config.py` 集中默认 session SQLite 路径、Evidence 阈值与 top-k、Trace 摘要限制和工具调用预算。
- CLI 与 Streamlit 共同显示 `APP_NAME` 和 `APP_VERSION`。
- 新 State、JSONL 历史、Markdown 报告和离线评测 JSON 均写入统一 `app_version`。
- SQLite 兼容判断继续只使用 `STATE_SCHEMA_VERSION`；旧 `2.0` checkpoint 加载行为保持不变。
- 历史升级文档中的 V2.0～V2.3 阶段名称及兼容注释保留，因为它们不是当前应用版本声明。

## 验证

- 定向 pytest：`18 passed`。
- 全量 pytest：`108 passed`。
- regression：25/25，100%。
- challenge：14/14，100%。
- 新增测试覆盖版本单一来源、CLI/Streamlit 引用、应用与 schema 区分、旧 checkpoint 加载、新历史记录 `app_version`。
- `git diff --check` 作为最终门槛执行。

## 范围确认

本任务完成后停止。未继续修改 README、清理目录或处理部署。
