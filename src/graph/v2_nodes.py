import re
from typing import Any
from uuid import uuid4

from src.graph.nodes import (
    TASK_DEPENDENCY, TASK_DOC_QA, TASK_ENV, TASK_GENERAL, TASK_LOG, TASK_STARTUP, TASK_STRUCTURE,
    extract_key_entities, plan_task,
)
from src.graph.state import EngineeringAssistantState
from src.evidence import (
    accepted_evidence_for_prompt, filter_evidence, normalize_and_deduplicate_evidence,
    prioritize_evidence_coverage, rank_evidence,
)
from src.evidence.validation import validate_answer_evidence
from src.llm.client import call_llm
from src.models.diagnosis import EvidenceItem, InvestigationStep
from src.retrieval import tool_result_to_evidence
from src.tools.executor import execute_tool
from src.observability.trace import append_trace_event, fail_event, finish_event, start_event


def _visit(state: EngineeringAssistantState, node: str) -> list[str]:
    return [*state.get("node_history", []), node]


def normalize_request(state: EngineeringAssistantState) -> EngineeringAssistantState:
    question = " ".join(state.get("current_user_input", state.get("user_question", "")).split())
    lower = question.lower()
    symptoms: list[str] = list(state.get("accumulated_symptoms", []))
    for marker in ("modulenotfounderror", "no module named", "traceback", "api key not found", "无法启动", "报错", "异常", "失败", "坏了"):
        if marker in lower and marker not in symptoms:
            symptoms.append(marker)
    environment: dict[str, Any] = dict(state.get("accumulated_environment", {}))
    for name in ("python", "streamlit", "docker", "windows", "linux", "chroma", "deepseek"):
        if name in lower:
            environment.setdefault("keywords", [])
            if name not in environment["keywords"]:
                environment["keywords"].append(name)
    file_entities = extract_key_entities(question)
    module_match = re.search(r"no module named\s+['\"]?([\w.-]+)", question, re.I)
    if module_match:
        environment["missing_module"] = module_match.group(1)
    return {
        **state, "normalized_question": question, "symptoms": symptoms, "environment": environment,
        "accumulated_symptoms": symptoms, "accumulated_environment": environment,
        "key_entities": file_entities, "node_history": _visit(state, "normalize_request"),
    }


def classify_fault(state: EngineeringAssistantState) -> EngineeringAssistantState:
    if state.get("answered_pending_question") and state.get("fault_category"):
        return {
            **state, "task_type": state["fault_category"],
            "node_history": _visit(state, "classify_fault"),
        }
    classified = plan_task(state)
    return {
        **state, **classified, "fault_category": classified["task_type"],
        "node_history": _visit(state, "classify_fault"),
    }


def check_information(state: EngineeringAssistantState) -> EngineeringAssistantState:
    question = state.get("normalized_question", "").lower()
    technical_token = bool(re.search(r"[a-z][a-z0-9_.-]{2,}", question, re.I))
    category = state.get("fault_category")
    directly_investigable = category in {TASK_STRUCTURE, TASK_DOC_QA}
    actionable = bool(
        state.get("answered_pending_question") or
        state.get("key_entities") or state.get("symptoms") or
        directly_investigable or technical_token or
        any(term in question for term in ("requirements", ".env", "api_key", "readme", "python -m", "streamlit", "traceback", "docker", "config", "workflow", "state.py", "nodes.py", "向量", "仿真", "工程", "资料", "日志", "项目功能", "主要功能", "架构"))
    )
    vague_device = any(term in question for term in ("设备坏了", "机器坏了", "不能用了", "有问题怎么办"))
    missing: list[str] = []
    if not question:
        missing.append("具体问题描述")
    elif category == TASK_STARTUP and not state.get("answered_pending_question"):
        has_command = bool(re.search(r"(?:python|streamlit|uvicorn|flask|docker|npm|poetry|pytest)\s+[^，。；\n]+", question, re.I))
        has_error = any(term in question for term in ("traceback", "error:", "exception", "modulenotfounderror", "no module named"))
        environment_keywords = state.get("environment", {}).get("keywords", [])
        has_environment = bool(environment_keywords or re.search(r"python\s*\d|windows|linux|macos|venv|conda", question, re.I))
        has_working_directory = bool(re.search(r"(?:执行目录|运行目录|工作目录|cwd|目录)\s*[:：为是]?\s*[^，。；\n]+", question, re.I))
        # A concrete command, error, environment, or directory gives the project a
        # usable investigation anchor. With none of them, only the user can supply
        # the runtime facts, so do not infer them from the repository.
        if not any((has_command, has_error, has_environment, has_working_directory, state.get("key_entities"))):
            missing.extend([
                "实际启动命令",
                "完整错误信息或 Traceback",
                "运行环境（操作系统、Python/运行时版本和虚拟环境）",
                "执行命令时所在目录",
            ])
    elif vague_device or not actionable:
        missing.extend(["设备或软件类型", "具体现象或完整错误信息", "复现步骤和运行环境"])
    needs = bool(missing)
    clarification = ""
    if needs:
        clarification = "请补充以下信息：\n" + "\n".join(f"- {item}" for item in missing)
    return {
        **state, "missing_information": missing, "needs_clarification": needs,
        "clarification_question": clarification, "node_history": _visit(state, "check_information"),
    }


def route_after_information(state: EngineeringAssistantState) -> str:
    return "ask_clarification" if state.get("needs_clarification") else "build_investigation_plan"


def ask_clarification(state: EngineeringAssistantState) -> EngineeringAssistantState:
    question = state.get("clarification_question") or "请补充具体故障现象、错误信息和运行环境。"
    return {
        **state, "context_enough": False, "needs_clarification": True,
        "confidence": 0.1,
        "clarification_question": question,
        "final_answer": f"当前信息不足，暂不执行项目扫描或知识库检索。\n\n{question}",
        "node_history": _visit(state, "ask_clarification"),
    }


def _step(index: int, objective: str, tool_name: str, parameters: dict[str, Any]) -> InvestigationStep:
    return {"step_id": f"step_{index}", "objective": objective, "tool_name": tool_name,
            "parameters": parameters, "status": "pending", "result_summary": ""}


def build_investigation_plan(state: EngineeringAssistantState) -> EngineeringAssistantState:
    category = state.get("fault_category")
    question = state.get("normalized_question", state.get("user_question", ""))
    architecture_responsibility_query = any(
        term in question.lower()
        for term in ("v2 工作流", "evidence pipeline", "evidence 流程", "sqlite 会话恢复", "会话恢复")
    )
    plans: dict[str, list[InvestigationStep]] = {
        TASK_DEPENDENCY: [_step(1, "读取依赖声明", "read_text_file", {"file_path": "requirements.txt"}),
                          _step(2, "搜索导入与报错模块", "search_code_files", {"keyword": state.get("environment", {}).get("missing_module") or "import "}),
                          _step(3, "检索依赖排障经验", "search_knowledge_base", {"query": question}),
                          *([_step(4, "读取问题指向的入口", "read_text_file", {"file_path": "src/main.py"})] if "main.py" in state.get("key_entities", []) else [])],
        TASK_ENV: [_step(1, "读取环境变量模板", "read_text_file", {"file_path": ".env.example"}),
                   _step(2, "搜索环境变量加载逻辑", "search_code_files", {"keyword": "load_dotenv"}),
                   _step(3, "检索环境配置经验", "search_knowledge_base", {"query": question}),
                   _step(4, "读取项目配置说明", "read_text_file", {"file_path": "README.md"})],
        TASK_STARTUP: [_step(1, "扫描项目入口结构", "scan_project_tree", {"root_dir": "."}),
                       _step(2, "读取启动说明", "read_text_file", {"file_path": "README.md"}),
                       _step(3, "读取 CLI 入口", "read_text_file", {"file_path": "src/main.py"}),
                       _step(4, "读取依赖声明", "read_text_file", {"file_path": "requirements.txt"}),
                       (_step(5, "检索启动排障经验", "search_knowledge_base", {"query": question}) if "docker" in question.lower()
                        else _step(5, "读取问题指向的入口", "read_text_file", {"file_path": "tests/eval_agent.py" if "tests.eval_agent" in question.lower() else "streamlit_app.py"}))],
        TASK_STRUCTURE: ([_step(1, "读取 V2 工作流定义", "read_text_file", {"file_path": "src/graph/workflow.py"}),
                         _step(2, "读取 V2 节点职责", "read_text_file", {"file_path": "src/graph/v2_nodes.py"}),
                         _step(3, "读取正式会话恢复文档", "read_text_file", {"file_path": "docs/multiturn_sessions.md"}),
                         _step(4, "读取 SQLite 会话存储", "read_text_file", {"file_path": "src/storage/session_store.py"}),
                         _step(5, "读取 Agent 服务与恢复编排", "read_text_file", {"file_path": "src/agent/service.py"}),
                         _step(6, "读取跨轮 State 合并", "read_text_file", {"file_path": "src/models/session.py"}),
                         _step(7, "读取页面会话恢复入口", "read_text_file", {"file_path": "streamlit_app.py"}),
                         _step(8, "读取正式 Evidence 文档", "read_text_file", {"file_path": "docs/evidence_pipeline.md"})]
                        if architecture_responsibility_query else
                        [_step(1, "读取 State 定义", "read_text_file", {"file_path": "src/graph/state.py"}),
                         _step(2, "读取节点定义", "read_text_file", {"file_path": "src/graph/nodes.py"}),
                         _step(3, "读取工作流定义", "read_text_file", {"file_path": "src/graph/workflow.py"}),
                         _step(4, "读取 CLI 入口", "read_text_file", {"file_path": "src/main.py"})]),
        TASK_DOC_QA: [_step(1, "读取项目说明", "read_text_file", {"file_path": "README.md"})],
        TASK_LOG: [_step(1, "搜索日志处理线索", "search_code_files", {"keyword": "Traceback"}),
                   _step(2, "检索日志排障经验", "search_knowledge_base", {"query": question})],
        TASK_GENERAL: [_step(1, "扫描项目结构", "scan_project_tree", {"root_dir": "."}),
                       _step(2, "搜索问题关键字", "search_code_files", {"keyword": question[:40]}),
                       _step(3, "检索向量资料", "search_vector_knowledge_base", {"query": question, "top_k": 3})],
    }
    return {**state, "investigation_plan": plans.get(category, plans[TASK_GENERAL]),
            "current_step_index": 0, "node_history": _visit(state, "build_investigation_plan")}


def _source_type(tool_name: str) -> str:
    if tool_name == "search_knowledge_base": return "local_kb"
    if tool_name == "search_vector_knowledge_base": return "vector_kb"
    return "project"


def _context_field(tool_name: str) -> str:
    if tool_name == "search_knowledge_base": return "knowledge_context"
    if tool_name == "search_vector_knowledge_base": return "vector_context"
    return "retrieved_context"


def execute_investigation(state: EngineeringAssistantState) -> EngineeringAssistantState:
    results = list(state.get("tool_results", [])); evidence = list(state.get("evidence", []))
    errors = list(state.get("errors", [])); history = list(state.get("tool_history", []))
    matched = list(state.get("matched_files", [])); plan = [dict(item) for item in state.get("investigation_plan", [])]
    budget = dict(state.get("execution_budget", {"max_tool_calls": 8, "tool_calls_used": 0}))
    contexts = {key: state.get(key, "") for key in ("retrieved_context", "knowledge_context", "vector_context")}
    compatibility_names = {
        TASK_DEPENDENCY: "search_imports", TASK_ENV: "search_env_config", TASK_STARTUP: "scan_project",
        TASK_STRUCTURE: "read_source_files", TASK_DOC_QA: "retrieve_context", TASK_LOG: "retrieve_context",
        TASK_GENERAL: "retrieve_context",
    }
    compatibility_name = compatibility_names.get(state.get("fault_category"))
    if compatibility_name and compatibility_name not in history:
        history.append(compatibility_name)

    def vector_skip_reason() -> str:
        question = state.get("normalized_question", state.get("user_question", "")).lower()
        external_knowledge = any(term in question for term in (
            "802.11", "sbx", "sb3500", "receiver", "simulation", "仿真", "外部",
            "行业", "操作规范", "工程知识", "知识库", "资料里", "rag 项目", "chroma",
        ))
        if external_knowledge:
            return ""
        if state.get("fault_category") in {TASK_STRUCTURE, TASK_DOC_QA} or state.get("key_entities"):
            return "task_does_not_require_external_knowledge"
        project_evidence = [
            entry for entry in evidence
            if entry.get("source_type") == "project"
            and not entry.get("metadata", {}).get("auxiliary")
        ]
        if project_evidence:
            return "sufficient_project_evidence"
        return ""

    for index, item in enumerate(plan):
        if budget.get("tool_calls_used", 0) >= budget.get("max_tool_calls", 8):
            item["status"] = "skipped"; item["result_summary"] = "执行预算已耗尽"; continue
        item["status"] = "running"
        skip_reason = vector_skip_reason() if item["tool_name"] == "search_vector_knowledge_base" else ""
        result = execute_tool(item["tool_name"], item["parameters"], results,
                              trace_events=state.get("trace_events"),
                              trace_context={key: state.get(key, "") for key in ("run_id", "session_id", "turn_id")},
                              skip_reason=skip_reason or None)
        results.append(result); history.append(item["tool_name"])
        if result["status"] != "skipped": budget["tool_calls_used"] = budget.get("tool_calls_used", 0) + 1
        item["status"] = "done" if result["status"] in ("success", "empty") else result["status"]
        item["result_summary"] = (
            skip_reason if result["status"] == "skipped" and skip_reason
            else result["content"][:240] if result["content"]
            else (result["error"] or {}).get("message", "")
        )
        if result["error"]: errors.append(result["error"])
        if result["status"] == "success":
            field = _context_field(item["tool_name"])
            contexts[field] = (contexts[field] + f"\n\n## {item['objective']}\n{result['content']}").strip()
            adapted_evidence = tool_result_to_evidence(
                result, [state.get("fault_category", ""), item.get("objective", "")],
            )
            sources = ([entry["source"] for entry in adapted_evidence]
                       if adapted_evidence else result["matched_sources"] or [item["tool_name"]])
            for source in sources:
                if source not in matched: matched.append(source)
            if adapted_evidence:
                for entry in adapted_evidence:
                    entry["metadata"].update({"tool_name": item["tool_name"], "step_id": item["step_id"],
                                              "investigation_objective": item.get("objective", "")})
                evidence.extend(adapted_evidence)
                continue
            for source in sources:
                ev: EvidenceItem = {"evidence_id": str(uuid4()), "source_type": _source_type(item["tool_name"]),
                    "citation_id": "",
                    "source": source, "locator": None, "content": result["content"][:2000], "relevance": None,
                    "status": "unreviewed", "supports": [state.get("fault_category", "")],
                    "metadata": {"tool_name": item["tool_name"], "step_id": item["step_id"]}}
                evidence.append(ev)
    return {**state, **contexts, "investigation_plan": plan, "tool_results": results, "evidence": evidence,
            "errors": errors, "tool_history": history, "matched_files": matched,
            "current_step_index": len(plan), "execution_budget": budget,
            "node_history": _visit(state, "execute_investigation")}


def evaluate_evidence(state: EngineeringAssistantState) -> EngineeringAssistantState:
    evidence = normalize_and_deduplicate_evidence(state.get("evidence", []))
    file_entities = {"dockerfile", "readme.md", "requirements.txt", ".env", ".env.example", "main.py", "state.py", "nodes.py", "workflow.py"}
    explicit_entities = [
        entity for entity in state.get("key_entities", [])
        if "." in entity or entity.lower() in file_entities
    ]
    question = state.get("normalized_question", state.get("user_question", ""))
    evidence = filter_evidence(evidence, query=question, explicit_file_entities=explicit_entities)
    evidence = rank_evidence(evidence, explicit_file_entities=explicit_entities)
    lowered_question = question.lower()
    composite_architecture_query = (
        "workflow" in lowered_question or "工作流" in lowered_question
    ) and "evidence" in lowered_question and any(
        term in lowered_question for term in ("sqlite", "session", "会话恢复")
    )
    if composite_architecture_query:
        evidence = prioritize_evidence_coverage(evidence, [
            ("workflow", ("src/graph/workflow.py",), ("build_workflow", "add_node")),
            ("evidence_pipeline", ("docs/evidence_pipeline.md",), ("evidence pipeline", "normalize", "filter")),
            ("sqlite_checkpoint", ("src/storage/session_store.py",),
             ("save_session_state", "load_session_state", "delete_session")),
            ("resume_service", ("src/agent/service.py",), ("resume_diagnosis", "load_session_state")),
            ("session_merge", ("src/models/session.py",), ("merge_user_turn", "previous_state")),
            ("ui_restore", ("streamlit_app.py",), ("_load_session", "恢复会话")),
        ])
    project_count = 0; knowledge_count = 0
    for item in evidence:
        if item["status"] == "accepted":
            if item["source_type"] == "project": project_count += 1
            else: knowledge_count += 1
    sources = []
    for item in evidence:
        if item.get("status") != "accepted":
            continue
        for source in [item.get("source", ""), *item.get("metadata", {}).get("merged_sources", [])]:
            normalized_source = str(source).replace("\\", "/").lower()
            if normalized_source not in sources:
                sources.append(normalized_source)
    explicit_missing = []
    for entity in explicit_entities:
        if not any(source.endswith("/" + entity.lower()) or source == entity.lower() for source in sources):
            explicit_missing.append(entity)
    question = question.lower()
    project_text = "\n".join(
        item.get("content", "").lower() for item in evidence
        if item.get("status") == "accepted" and item.get("source_type") == "project"
    )
    asks_for_missing_container_config = (
        any(term in question for term in ("docker", "compose"))
        and not any(term in project_text for term in ("dockerfile", "docker-compose.yml", "docker-compose.yaml"))
    )
    asks_for_missing_yaml_config = (
        any(term in question for term in ("yaml", "yml", "配置文件"))
        and any(term in question for term in ("缺", "找不到", "没有"))
        and not re.search(r"(?:config|settings|application)[^\n]{0,20}\.ya?ml", project_text)
    )
    evidence_gap = asks_for_missing_container_config or asks_for_missing_yaml_config
    enough = (
        project_count > 0 or (state.get("fault_category") in (TASK_LOG, TASK_GENERAL) and knowledge_count > 0)
    ) and not explicit_missing and not evidence_gap
    confidence = min(0.85, 0.25 + project_count * 0.2 + knowledge_count * 0.1) if enough else 0.15
    missing = list(state.get("missing_information", []))
    for entity in explicit_missing:
        if entity not in missing: missing.append(entity)
    if asks_for_missing_container_config and "Docker/Compose 配置是否存在" not in missing:
        missing.append("Docker/Compose 配置是否存在")
    if asks_for_missing_yaml_config and "实际使用的 YAML 配置文件名与路径" not in missing:
        missing.append("实际使用的 YAML 配置文件名与路径")
    if not enough and "可验证的项目文件或日志证据" not in missing:
        missing.append("可验证的项目文件或日志证据")
    needs = not enough and not explicit_missing and not state.get("errors") and not state.get("matched_files")
    clarification = state.get("clarification_question", "")
    if needs and not clarification:
        clarification = "请补充完整错误日志、实际运行命令，以及相关配置或源码文件路径。"
    return {**state, "evidence": evidence, "context_enough": enough, "confidence": confidence,
            "missing_information": missing, "needs_clarification": needs,
            "missing_entities": explicit_missing,
            "clarification_question": clarification, "node_history": _visit(state, "evaluate_evidence")}


def route_after_evidence(state: EngineeringAssistantState) -> str:
    return "ask_clarification" if state.get("needs_clarification") else "generate_answer_v2"


def _architecture_responsibility_section(question: str, accepted: list[EvidenceItem]) -> str:
    lowered = question.lower()
    if not (("workflow" in lowered or "工作流" in lowered) and "evidence" in lowered
            and any(term in lowered for term in ("sqlite", "session", "会话恢复"))):
        return ""

    def citation(source_suffix: str) -> str:
        for item in accepted:
            source = str(item.get("source", "")).replace("\\", "/").lower()
            if source == source_suffix or source.endswith("/" + source_suffix):
                return f"[{item.get('citation_id')}]"
        return "[待补证据]"

    return (
        "## 架构职责覆盖\n"
        f"- V2 工作流：`src/graph/workflow.py` 负责组装并连接 LangGraph V2 节点。{citation('src/graph/workflow.py')}\n"
        f"- Evidence pipeline：`docs/evidence_pipeline.md` 说明 Evidence 的规范化、过滤、排序、Prompt 选择和引用校验链路。{citation('docs/evidence_pipeline.md')}\n"
        f"- SQLite checkpoint CRUD：`src/storage/session_store.py` 负责会话 State 的保存、加载、列举和删除。{citation('src/storage/session_store.py')}\n"
        f"- 恢复并继续诊断：`src/agent/service.py` 的 `resume_diagnosis` 加载 checkpoint 后继续运行。{citation('src/agent/service.py')}\n"
        f"- 跨轮 State 合并：`src/models/session.py` 的 `merge_user_turn` 合并上一轮 State 与本轮输入。{citation('src/models/session.py')}\n"
        f"- 页面恢复入口：`streamlit_app.py` 提供历史会话选择和恢复操作，再调用服务层继续诊断。{citation('streamlit_app.py')}"
    )


def generate_answer_v2(state: EngineeringAssistantState) -> EngineeringAssistantState:
    accepted = accepted_evidence_for_prompt(
        state.get("evidence", []), top_k=state.get("evidence_top_k"),
    )
    facts = "\n".join(
        f"- [{item.get('citation_id') or item['source_type']}] {item['source']}" for item in accepted
    ) or "- 暂无可确认事实"
    evidence_details = "\n\n".join(
        f"[{item.get('citation_id') or item['source_type']}] {item['source']}\n{item['content'][:800]}" for item in accepted
    ) or "暂无"
    facts_heading = "已确认事实" if accepted else "证据状态"
    missing = "、".join(state.get("missing_information", [])) or "无"
    confidence = state.get("confidence", 0.0)
    architecture_section = _architecture_responsibility_section(
        state.get("normalized_question", state.get("user_question", "")), accepted,
    )
    cautious = "现有证据不足，以下仅为可能方向，不能视为已确定根因。" if not state.get("context_enough") else "已获得可核验项目证据，但仍建议按步骤复核。"
    rule_answer = (
        f"## 问题判断\n用户问题：{state.get('user_question', '')}\n\n{cautious}\n\n## {facts_heading}\n{facts}\n\n"
        f"## 可能原因\n与“{state.get('fault_category', '工程问题')}”相关的依赖、配置、入口或运行环境不一致仍需逐项确认。\n\n"
        "## 建议排查步骤\n" + "\n".join(f"{i+1}. {step['objective']}" for i, step in enumerate(state.get("investigation_plan", []))) +
        f"\n\n## 证据来源\n{facts}\n\n## 仍缺少的信息\n{missing}\n\n"
        f"{architecture_section + chr(10) + chr(10) if architecture_section else ''}"
        f"## 可信程度\n{confidence:.0%}\n\n## 风险提示\n执行修改或删除操作前请备份；不要在报告中粘贴真实密钥。"
    )
    prompt = (
        "请基于以下已接纳证据生成简洁工程排障报告。不得把工具错误当事实；证据不足时必须使用可能、待确认等表达。\n"
        f"用户问题：{state.get('user_question')}\n任务类型：{state.get('fault_category')}\n"
        f"证据来源：{facts}\n证据内容：\n{evidence_details}\n缺失信息：{missing}\n规则草案：\n{rule_answer}"
    )
    llm_event = start_event(run_id=state.get("run_id", ""), session_id=state.get("session_id", ""),
                            turn_id=state.get("turn_id", ""), event_type="llm", name="generate_answer",
                            input_summary={"prompt_chars": len(prompt), "evidence_count": len(accepted)})
    llm_answer = call_llm(prompt)
    if llm_answer.startswith("LLM_ERROR:"):
        state["trace_events"] = append_trace_event(state.get("trace_events"), fail_event(llm_event, llm_answer))
    else:
        state["trace_events"] = append_trace_event(state.get("trace_events"), finish_event(llm_event, {"response_chars": len(llm_answer)}))
    final = rule_answer if llm_answer.startswith("LLM_ERROR:") else llm_answer
    if architecture_section and "## 架构职责覆盖" not in final:
        final = f"{final}\n\n{architecture_section}"
    if llm_answer.startswith("LLM_ERROR:"):
        final += f"\n\n> LLM 不可用，已使用规则降级：{llm_answer.replace('LLM_ERROR:', '').strip()}"
    validation_event = start_event(
        run_id=state.get("run_id", ""), session_id=state.get("session_id", ""),
        turn_id=state.get("turn_id", ""), event_type="validation", name="citation_validation",
        input_summary={"evidence_count": len(state.get("evidence", []))},
    )
    try:
        validation = validate_answer_evidence(
            final_answer=final, evidence=state.get("evidence", []), top_k=state.get("evidence_top_k"),
            explicit_file_entities=state.get("key_entities", []),
        )
        state["trace_events"] = append_trace_event(state.get("trace_events"), finish_event(validation_event, validation))
    except Exception as exc:
        state["trace_events"] = append_trace_event(state.get("trace_events"), fail_event(validation_event, exc))
    return {**state, "final_answer": final, "analysis": cautious,
            "risk_level": "medium" if not state.get("context_enough") else "low",
            "node_history": _visit(state, "generate_answer_v2")}
