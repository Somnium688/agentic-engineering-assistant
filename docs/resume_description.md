# 简历项目描述

## 简历项目名称

基于 LangGraph 的工程资料智能排障 Agent

## 简历项目描述

设计并实现一个面向工程项目排障场景的 Agent 系统，基于 LangGraph 构建条件边工作流，支持项目结构扫描、源码搜索、文件读取、本地知识库检索、多轮 query rewrite 和 LLM 证据化报告生成。系统能够识别依赖安装、环境变量配置、项目启动、代码结构解释、报错日志分析等任务，并通过 `missing_entities` 机制避免分析不存在的关键文件。

## 技术栈

- Python
- LangGraph
- Streamlit
- DeepSeek / OpenAI-compatible API
- python-dotenv
- Markdown 本地知识库
- JSON 自动评估脚本

## 项目亮点

- 使用 LangGraph `StateGraph` 和 `add_conditional_edges` 实现动态工具路由。
- 实现项目结构扫描、源码搜索、文件读取和本地知识库检索工具。
- 支持上下文不足自动判断和 query rewrite 多轮检索。
- 设计 `key_entities` / `missing_entities` 防胡编机制，避免 LLM 假装分析不存在的文件。
- 将项目文件证据与知识库经验建议区分，提升回答可信度。
- 接入 LLM 生成结构化工程排障报告，并支持无 Key 时规则降级。
- 提供 Streamlit 可视化页面，展示 Agent 执行轨迹。
- 构建 9 条自动评估用例，覆盖核心流程，Pass Rate 100%。

## 可量化成果

- 支持 7 类工程问题任务分类。
- 提供 4 类本地工具能力：项目扫描、源码搜索、文件读取、知识库检索。
- 支持最多 2 轮 query rewrite 自动重试。
- 自动评估测试集 9/9 通过，Pass Rate 100%。
- Streamlit 页面可展示工具调用、命中文件、查询历史、缺失实体和最终报告。

## 面试口述版介绍

这个项目是我做的一个工程排障 Agent。它不是简单把问题发给大模型，而是先用 LangGraph 判断任务类型，再通过条件边动态选择工具，比如扫描项目结构、搜索源码、读取 requirements 或 README、检索本地知识库。检索后会判断上下文是否足够，如果不足就改写查询再检索。为了避免胡编，我设计了 `missing_entities`，比如用户问 docker-compose.yml，但项目里没有这个文件，Agent 会明确说明证据不足。最后系统会把项目证据和知识库经验交给 LLM，生成结构化排障报告。我还做了 Streamlit 页面和自动评估脚本，目前 9 条测试用例全部通过。
