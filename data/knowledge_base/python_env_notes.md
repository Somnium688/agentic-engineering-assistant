# Python 环境与依赖排障笔记

## requirements.txt 与虚拟环境

- 建议使用 `python -m pip install -r requirements.txt`，确保依赖安装到当前 Python 解释器。
- 使用 `python -c "import sys; print(sys.executable)"` 查看当前解释器路径。
- 使用 `python -m pip --version` 确认 pip 属于同一个解释器。
- 如果命令行和 IDE 使用不同解释器，可能出现终端可运行但 IDE 报缺包，或反过来的情况。

## .env / API_KEY / load_dotenv 常见问题

- `.env` 文件默认不会自动生效，Python 程序通常需要调用 `load_dotenv()`。
- 变量名必须和代码读取的名称完全一致，例如 `OPENAI_API_KEY` 或 `DEEPSEEK_API_KEY`。
- 修改 `.env` 后需要重启进程。
- 不要在日志中打印 API Key 原文，只验证变量是否存在。

## python -m src.main 启动问题

- `python -m src.main` 应在项目根目录运行。
- 如果提示找不到 `src`，通常是当前工作目录不正确。
- 如果提示缺少依赖，优先检查当前解释器和 pip 是否一致。
