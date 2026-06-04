# 简历与面试材料

## 简历项目名称

Agentic Engineering Assistant：基于 LangGraph 的工程资料智能排障 Agent

## 简历项目描述

基于 LangGraph 构建工程项目智能排障 Agent，支持项目扫描、源码搜索、文件读取、本地知识库检索和外部 Chroma 向量库检索。系统通过 State 管理中间上下文，通过条件边动态路由工具调用，并结合 `context_enough` 与 `missing_entities` 机制降低 LLM 在证据不足场景下的胡编风险。项目提供 Streamlit 交互页面、历史记录保存、Markdown 报告生成，并建立 regression / challenge 双评估体系验证 Agent 效果。

## 技术栈

Python、LangGraph、LangChain 工具接口、Chroma、sentence-transformers、DeepSeek API、Streamlit、dotenv、Markdown。

## 项目亮点

- 使用 LangGraph 将 Agent 构建为可控状态机，支持节点化工具调用和条件边路由。
- 实现项目扫描、源码搜索、文件读取、本地知识库检索、外部 Chroma 检索等多工具协作。
- 接入第一个 RAG 项目的 Chroma 向量库，通过环境变量读取外部 `data/chroma`，实现两个项目解耦。
- 设计 `context_enough` 判断上下文是否足够，避免证据不足时直接生成结论。
- 设计 `missing_entities` 记录未覆盖的关键实体，约束最终回答边界。
- 提供 Streamlit 页面、历史记录和 Markdown 报告保存，支持演示和复盘。
- 建立 regression / challenge 双评估体系，分别验证核心回归能力和复杂边界问题处理能力。

## 可量化结果

- 完成 1 个独立可运行的 LangGraph Agent 工程项目。
- 实现 5 类核心工具能力：项目扫描、源码搜索、文件读取、本地知识库检索、Chroma 向量检索。
- 建立 2 套评估体系：regression 约 25 条，challenge 约 14 条。
- 当前 regression 与 challenge 通过率均约 90% 以上，具体以本地评估结果为准。
- 支持 2 类持久化产物：历史记录和 Markdown 报告。

## 面试口述版

我做了一个基于 LangGraph 的工程资料智能排障 Agent。它的目标不是简单聊天，而是帮助用户理解一个真实工程项目。用户提问后，Agent 会根据问题自动选择工具，比如扫描项目结构、搜索源码、读取文件、查本地知识库，或者读取第一个 RAG 项目构建好的 Chroma 向量库。所有工具结果都会写入 LangGraph 的 State，再由条件边判断下一步是继续补充证据，还是生成最终回答。

这个项目里我重点解决了两个问题。第一个是多工具流程的可控性，所以我用 LangGraph 把流程拆成节点和条件边。第二个是 LLM 胡编问题，所以我设计了 `context_enough` 和 `missing_entities`。如果上下文不够，Agent 会继续检索；如果关键实体没有证据覆盖，最终回答会明确说明限制，而不是猜测。

为了让项目更完整，我还做了 Streamlit 页面、历史记录保存和 Markdown 报告生成，并且设计了 regression 和 challenge 两套评估。regression 用来保证项目扫描、搜索、读取、检索这些核心能力不退化；challenge 用来测试模糊问题、边界问题和复杂多工具协作。目前两套评估通过率都在 90% 以上。

## 简历精简版

- 基于 LangGraph 构建工程资料智能排障 Agent，支持项目扫描、源码搜索、文件读取、本地知识库检索和外部 Chroma 向量检索。
- 设计 `context_enough` 与 `missing_entities` 防胡编机制，在证据不足时继续检索或显式说明限制。
- 接入第一个 RAG 项目的 Chroma 向量库，实现知识库构建项目与 Agent 应用项目解耦。
- 实现 Streamlit 页面、历史记录、Markdown 报告保存和 regression / challenge 双评估体系，评估通过率约 90% 以上。
