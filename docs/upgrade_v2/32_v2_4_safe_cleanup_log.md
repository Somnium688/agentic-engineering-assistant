# V2.4 第一轮低风险目录清理日志

> 执行日期：2026-07-13。范围严格限制为审计报告已判定可安全删除的缓存、两份一次性日志和三份经哈希复核的重复评测报告。

## 实际删除内容

- 项目工作区内全部 `__pycache__/`、`*.pyc` 和 `.pytest_cache/`，包括 `.venv` 内可重建的 Python bytecode/cache；未删除虚拟环境包。
- `outputs/streamlit_v2_3_acceptance.stdout.log`
- `outputs/streamlit_v2_3_acceptance.stderr.log`
- `eval_results/eval_report_all_20260614_220221.json`
- `eval_results/eval_report_challenge_20260713_120008.json`
- `eval_results/eval_report_regression_20260713_115849.json`

每组对应的 `latest` 文件均保留。测试与评测运行重新生成缓存后，已再次清除；最终复核为 0 个 `__pycache__`/`.pytest_cache` 目录和 0 个 `.pyc` 文件。

## 文件数量与空间变化

清理前目标集合：

- 缓存目录：939 个；缓存文件：6,361 个，其中 `.pyc` 6,356 个。
- 指定一次性日志：2 个。
- 经确认的重复时间戳报告：3 个。
- 目标文件合计：6,366 个。
- 缓存 76,044,359 bytes，日志 323 bytes，重复报告 173,134 bytes。

最终相对清理前减少 6,366 个目标文件、76,217,816 bytes（约 72.69 MiB）。验证过程一度重新生成 328 个缓存目录、2,703 个缓存文件（20,067,455 bytes），这些缓存在所有测试完成后再次删除。

评测命令按既定行为新增了本次 regression/challenge 时间戳 JSON，并更新相应 `latest`；这些新报告不是授权删除的重复副本，予以保留。

## SHA-256 删除前复核

| 删除的时间戳副本 | 保留的 latest | SHA-256 | 结果 |
| --- | --- | --- | --- |
| `eval_report_all_20260614_220221.json` | `eval_report_all_latest.json` | `39C6DBF3414267221BA3FF8B1C0A5E8B97D23F6C084D9048A24ECEF96E92CF2C` | 完全相同，已删除时间戳副本 |
| `eval_report_challenge_20260713_120008.json` | `eval_report_challenge_latest.json` | `E7F9A98C13318A117C0093316EE8B0F736079D17CF6D99B5FCF64B614C21134A` | 完全相同，已删除时间戳副本 |
| `eval_report_regression_20260713_115849.json` | `eval_report_regression_latest.json` | `FE9FA230EEDC385A772A9AFAED8B3DAA537A5B1EF3B0EF156DAC484E815D64C2` | 完全相同，已删除时间戳副本 |

哈希在初始盘点时及实际删除前各计算一次；两次均匹配。

## `.gitignore`

根 `.gitignore` 已显式新增：

```gitignore
.pytest_cache/
*.log
```

原有 `__pycache__/`、`*.pyc`、`outputs/*` 和 `eval_results/*` 规则保持不变。

## 验证结果

- `python -m compileall -q src streamlit_app.py tests`：通过。
- `python -m pytest -q`：108 passed（31.12s）。
- `python -m tests.eval_agent --mode regression`：25/25 passed。
- `python -m tests.eval_agent --mode challenge`：14/14 passed。
- `git diff --check`：在最终检查执行并记录。
- `git status --short`：在最终检查执行；用于展示工作区状态，不修改文件。

## 明确保留和未处理项

以下人工确认项或禁止项未处理：

- `src/graph/nodes.py` 与 `build_v1_workflow`；
- `tests/test_vector_rag_tool.py`；
- `docs/images/`；
- `docs/upgrade_v2/` 的既有文件；
- 面试、简历、演示文档；
- `outputs/history/` 与 `outputs/reports/` 中的其他文件；
- 其他旧评测报告和任何未授权目录。

本任务到此停止，不继续处理旧文档、截图、手工脚本或 V1 代码。
