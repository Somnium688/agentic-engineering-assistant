# LangGraph Agent 项目结构笔记

## 常见文件职责

- `state.py`：定义 LangGraph 节点之间传递的状态字段。
- `nodes.py`：实现任务分类、工具调用、上下文判断、分析和回答生成等节点逻辑。
- `workflow.py`：使用 `StateGraph` 组装节点和条件边，定义 Agent 执行流程。
- `main.py`：命令行入口，读取用户问题并调用 LangGraph workflow。

## 条件边与工具路由

LangGraph 项目中可以先通过 `plan_task` 判断任务类型，再由 `route_tools` 选择工具节点。工具节点执行后进入 `judge_context_enough`，如果上下文不足，可以通过 `rewrite_query` 改写查询并再次检索。

## 证据与经验建议的区别

项目文件检索结果代表当前项目事实。知识库检索结果只代表经验性建议，不能当作当前项目中真实存在的文件或配置。回答时应明确区分两者。
