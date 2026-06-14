# 面试演示脚本

## 演示目标

这份脚本用于 3 分钟内展示 Agentic Engineering Assistant 的核心能力：它如何接收工程问题、调用工具收集证据、判断上下文是否足够、生成回答，并保存历史记录和 Markdown 报告。

## 3 分钟演示流程

### 0:00 - 0:30 项目开场

可以这样介绍：

我做的是一个基于 LangGraph 的工程资料智能排障 Agent。它不是普通聊天机器人，而是面向真实代码仓库的工程助手。用户提出问题后，系统会先扫描项目、搜索源码、读取关键文件，再检索本地知识库和可选的外部 Chroma 向量库，最后基于这些证据生成回答和 Markdown 报告。

这个项目主要体现三点：第一，用 LangGraph 管理多步骤 Agent 流程；第二，用工具结果约束 LLM 回答；第三，用 regression 和 challenge 两套评估检查基础能力和边界问题。

### 0:30 - 0:50 启动 Streamlit

在项目根目录执行：

```bash
streamlit run streamlit_app.py
```

讲解时可以说：

这是项目的主要演示入口。页面左侧有示例问题和最近历史记录，中间区域用于输入工程问题并展示 Agent 的最终回答、核心状态和证据来源。

### 0:50 - 1:30 输入示例问题

推荐输入：

```text
请帮我解释这个项目中 state.py、nodes.py、workflow.py、main.py 分别负责什么。
```

讲解时可以说：

这个问题会触发代码结构解释类任务。Agent 会读取 LangGraph 相关源码文件，包括 `state.py`、`nodes.py`、`workflow.py` 和 `main.py`。这些文件不是模型凭空猜的，而是通过工具节点读取后写入 State。

运行完成后，重点展示页面中的几块信息：

- `任务类型`：说明系统如何分类用户问题。
- `context_enough`：说明当前证据是否足够生成回答。
- `matched_files`：说明回答依据来自哪些文件。
- `tool_history`：说明 Agent 调用了哪些工具节点。

### 1:30 - 2:00 查看 Agent 回答和证据

可以这样讲：

最终回答会解释每个文件的职责。比如 `state.py` 定义共享 State，`nodes.py` 定义任务分类、工具节点和判断逻辑，`workflow.py` 负责 LangGraph 条件边编排，`main.py` 是 CLI 入口。

我会同时打开页面里的“证据来源和执行轨迹”，看 `retrieved_context`、`knowledge_context`、`vector_context`、`tool_history` 和 `matched_files`。这样面试官可以看到回答不是只靠模型记忆，而是带有项目内证据链。

如果没有配置外部 Chroma，`vector_context` 可能显示未调用或无召回，这是正常情况。外部 Chroma 是可选增强能力，不影响项目扫描、源码搜索、文件读取和本地知识库能力。

### 2:00 - 2:25 查看历史记录和 Markdown 报告

讲解时可以说：

每次运行后，项目会把历史记录写入 `outputs/history/agent_history.jsonl`，并把 Markdown 报告写入 `outputs/reports/`。Streamlit 左侧可以查看最近历史记录，包括用户问题、任务类型、`context_enough`、缺失实体、命中文件和报告路径。

这些运行产物用于本地复盘和演示，但不会上传 GitHub。仓库只保留 `outputs/`、`outputs/history/`、`outputs/reports/` 和 `eval_results/` 的空目录结构，靠 `.gitkeep` 保留目录。

### 2:25 - 3:00 展示评估命令

在终端展示评估入口：

```bash
python -m tests.eval_agent --mode regression
python -m tests.eval_agent --mode challenge
python -m tests.eval_agent --mode all
```

讲解时可以说：

这里我把评估分成两类。`regression` 主要验证基础能力不退化，例如项目扫描、源码搜索、文件读取、检索和报告保存。`challenge` 用来测试更模糊或边界的问题，例如缺失文件、上下文不足、多工具协作和防胡编场景。

评估结果会写入 `eval_results/`。这个目录也是本地运行产物目录，结果 JSON 不上传仓库，但可以在面试或复盘时现场生成。

## 备选演示问题

如果想展示依赖排障，可以输入：

```text
运行 python main.py 时报错 ModuleNotFoundError: No module named 'dotenv'，请帮我结合 requirements.txt 和知识库分析原因。
```

这类问题会展示 `requirements.txt`、源码 import 搜索和知识库补充。

如果想展示防胡编机制，可以输入：

```text
请帮我分析这个项目中的 docker-compose.yml 为什么启动失败。
```

当前项目没有 `docker-compose.yml` 时，Agent 应该把它标记到 `missing_entities`，并说明不能直接分析不存在的文件内容。这能展示 `context_enough` 和 `missing_entities` 的作用。

## 结尾总结

可以这样收尾：

这个项目的重点不是只调用一次 LLM，而是把工程问题拆成可控流程：先分类，再用工具收集证据，然后判断上下文是否足够，最后生成带证据边界的回答和报告。通过 Streamlit、历史记录、Markdown 报告和评估脚本，项目既能运行演示，也能用于复盘和面试展示。
