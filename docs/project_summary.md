# 项目总结

## 一句话介绍

Agentic Engineering Assistant 是一个基于 LangGraph 的工程资料智能排障 Agent，能够结合项目扫描、源码搜索、文件读取、本地知识库和外部 Chroma 向量库，生成有证据约束的工程问答与 Markdown 报告。

## 项目定位

这个项目不是普通聊天助手，而是面向真实工程代码库的 Agent。它需要理解项目结构、定位源码证据、读取关键文件、检索知识库，并判断当前上下文是否足够回答问题。项目已经作为独立 Agent 仓库整理，可独立运行，也可复用第一个 RAG 项目的 Chroma 知识库。

## 核心流程

1. 用户在 Streamlit 页面提出工程问题。
2. LangGraph 初始化 State，保存问题、上下文、工具结果和控制字段。
3. Agent 根据问题选择项目扫描、源码搜索、文件读取、本地知识库检索或 Chroma 检索。
4. 工具结果写回 State，供后续节点继续判断。
5. `context_enough` 判断证据是否足够。
6. `missing_entities` 记录仍缺失的关键实体。
7. 证据足够后，LLM 生成回答和 Markdown 报告。
8. 系统保存历史记录，便于复盘和评估。

## 模块说明

- LangGraph 工作流：负责节点编排、条件路由和 State 管理。
- 项目扫描工具：读取目录结构，建立工程级上下文。
- 源码搜索工具：定位与问题相关的源码、配置和文档。
- 文件读取工具：读取关键文件内容，提供具体证据。
- 本地知识库：提供项目说明、经验沉淀和面试讲解资料。
- Chroma 检索：读取第一个 RAG 项目的外部向量库。
- Streamlit 页面：提供可演示的交互入口。
- 历史与报告模块：保存问答记录和 Markdown 报告。
- 评估模块：通过 regression / challenge 验证效果。

## 技术亮点

- 使用 LangGraph 构建可控 Agent 状态机，而不是简单链式调用。
- 将工具调用和 LLM 生成解耦，先查证据再回答。
- 通过条件边动态选择扫描、搜索、读取或检索。
- 通过 `context_enough` 判断是否进入最终回答。
- 通过 `missing_entities` 约束回答边界，降低胡编风险。
- 复用第一个 RAG 项目的 Chroma 数据，实现两个项目的工程化解耦。
- 建立 regression / challenge 双评估体系，兼顾稳定性和复杂问题能力。

## 难点与解决方案

难点一：Agent 容易在证据不足时直接回答。
解决方案：引入 `context_enough`，证据不足时继续检索或读取文件。

难点二：LLM 容易把缺失信息补成确定事实。
解决方案：引入 `missing_entities`，记录未覆盖的关键实体，并在回答中说明限制。

难点三：工程问题需要多种工具协作。
解决方案：用 LangGraph 将扫描、搜索、读取和检索拆成节点，通过 State 传递上下文。

难点四：当前 Agent 项目需要复用第一个 RAG 项目，但不能强耦合。
解决方案：通过 `VECTOR_RAG_CHROMA_DIR` 读取外部 Chroma 目录，Agent 项目保持独立运行。

## 评估结果

当前评估体系包括两类：

- regression：约 25 条，用于核心回归测试，当前通过率约 90% 以上。
- challenge：约 14 条，用于模糊和边界问题测试，当前通过率约 90% 以上。

具体结果以本地运行 `python -m tests.eval_agent --mode all` 为准。regression 保证基础能力不退化，challenge 检查复杂问题、多工具协作和防胡编表现。

## 汇报讲解思路

汇报时可以按“背景、架构、防错、验证、产物”的顺序讲：

1. 普通 RAG 只能检索资料，工程排障还需要读项目和查源码。
2. 系统架构是 Streamlit + LangGraph + 工具节点 + 知识库 + LLM。
3. LangGraph 通过 State 保存上下文，条件边决定下一步工具。
4. `context_enough` 与 `missing_entities` 用于减少证据不足时的胡编。
5. 第一个 RAG 项目构建 Chroma，当前 Agent 项目读取使用。
6. regression 保稳定，challenge 测边界，历史记录和 Markdown 报告用于复盘展示。
