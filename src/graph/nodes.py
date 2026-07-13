import re

from src.graph.state import EngineeringAssistantState
from src.llm.client import call_llm
from src.tools.code_search_tool import search_code_files
from src.tools.file_reader_tool import read_text_file
from src.tools.project_scanner_tool import scan_project_tree
from src.tools.rag_search_tool import search_knowledge_base
from src.tools.vector_rag_tool import search_vector_knowledge_base


TASK_DEPENDENCY = "依赖安装问题"
TASK_ENV = "环境变量 / API Key 配置问题"
TASK_STARTUP = "项目启动问题"
TASK_STRUCTURE = "代码结构解释"
TASK_LOG = "报错日志分析"
TASK_DOC_QA = "文档问答"
TASK_GENERAL = "通用工程问题分析"
KNOWLEDGE_TASKS = {TASK_DEPENDENCY, TASK_ENV, TASK_STARTUP, TASK_LOG}
VECTOR_KNOWLEDGE_TASKS = {TASK_DEPENDENCY, TASK_ENV, TASK_STARTUP, TASK_LOG, TASK_DOC_QA, TASK_GENERAL}

KNOWN_ENTITIES = [
    "docker-compose.yml",
    "docker-compose.yaml",
    "Dockerfile",
    "README.md",
    "requirements.txt",
    ".env.example",
    ".env",
    "main.py",
    "state.py",
    "nodes.py",
    "workflow.py",
    "config.py",
]

ENTITY_PATTERN = re.compile(
    r"(?<![\w.-])[\w.-]+\.(?:py|yml|yaml|json|toml|txt|md|env|ini|cfg|conf)(?![\w.-])",
    re.IGNORECASE,
)


def _contains_any(text: str, keywords: list[str]) -> bool:
    return any(keyword.lower() in text for keyword in keywords)


def _append_context(current_context: str, title: str, content: str) -> str:
    section = f"## {title}\n{content}"
    if section.strip() in current_context:
        return current_context
    return f"{current_context}\n\n{section}".strip() if current_context else section


def _context_preview(context: str, max_lines: int = 30) -> str:
    lines = context.splitlines()
    preview = "\n".join(lines[:max_lines])
    if len(lines) > max_lines:
        preview += f"\n... 上下文较长，仅展示前 {max_lines} 行。"
    return preview


def _extract_matched_files(text: str) -> list[str]:
    matched_files: list[str] = []
    for line in text.splitlines():
        if line.startswith("文件："):
            matched_files.append(line.replace("文件：", "", 1).strip())
            continue
        if ":" in line and not line.startswith(("错误：", "未找到关键词", "命中内容")):
            possible_path = line.split(":", 1)[0].strip()
            if "/" in possible_path or "\\" in possible_path or "." in possible_path:
                matched_files.append(possible_path)
    return matched_files


def _dedupe(items: list[str]) -> list[str]:
    result: list[str] = []
    for item in items:
        if item and item not in result:
            result.append(item)
    return result


def _dedupe_context_sections(context: str) -> str:
    sections = [section.strip() for section in context.split("\n\n") if section.strip()]
    return "\n\n".join(_dedupe(sections))


def extract_key_entities(user_question: str) -> list[str]:
    """Extract explicit files or key entities mentioned by the user."""
    entities: list[str] = []
    question_lower = user_question.lower()

    for entity in KNOWN_ENTITIES:
        if entity.lower() in question_lower:
            entities.append(entity)

    for match in ENTITY_PATTERN.findall(user_question):
        entities.append(match)

    return _dedupe(entities)


def _entity_is_matched(entity: str, context: str, matched_files: list[str]) -> bool:
    entity_lower = entity.lower()
    is_file_entity = "." in entity or entity in KNOWN_ENTITIES
    for matched_file in matched_files:
        normalized_file = matched_file.replace("\\", "/").lower()
        basename = normalized_file.rsplit("/", 1)[-1]
        if basename == entity_lower or normalized_file.endswith("/" + entity_lower):
            return True

    if is_file_entity:
        return False

    return entity_lower in context.lower()


def _source_file_entity_is_matched(entity: str, context: str, matched_files: list[str]) -> bool:
    """Match explicitly named source files against real file evidence."""
    entity_lower = entity.lower()
    source_evidence_lines = [
        line.lower()
        for line in context.splitlines()
        if line.startswith("文件：") or "-- " in line or "|-- " in line or "`-- " in line
    ]
    return _entity_is_matched(entity, context, matched_files) or any(
        line.endswith(entity_lower) or line.endswith(entity_lower + "/") or f"/{entity_lower}" in line
        for line in source_evidence_lines
    )


def _has_matched_file_fragment(matched_files: list[str], fragments: list[str]) -> bool:
    normalized_files = [matched_file.replace("\\", "/").lower() for matched_file in matched_files]
    return any(
        fragment.lower() in matched_file
        for matched_file in normalized_files
        for fragment in fragments
    )


def _asks_about_missing_docker_file(question: str, project_matched_files: list[str]) -> bool:
    question_lower = question.lower()
    if not _contains_any(question_lower, ["docker", "docker-compose", "compose", "dockerfile"]):
        return False
    return not _has_matched_file_fragment(
        project_matched_files,
        ["docker-compose.yml", "docker-compose.yaml", "dockerfile"],
    )


def _asks_about_missing_config_file(question: str, project_matched_files: list[str]) -> bool:
    question_lower = question.lower()
    if not _contains_any(question_lower, ["config.yaml", "config.yml", "settings.yaml", "yaml 配置"]):
        return False
    return not _has_matched_file_fragment(
        project_matched_files,
        ["config.yaml", "config.yml", "settings.yaml"],
    )


def _explicit_missing_file_entities(question: str, project_matched_files: list[str]) -> list[str]:
    explicit_files = [
        "docker-compose.yml",
        "docker-compose.yaml",
        "Dockerfile",
        "config.yaml",
        "config.yml",
        "settings.yaml",
        "settings.yml",
    ]
    question_lower = question.lower()
    missing_entities: list[str] = []

    for entity in explicit_files:
        if entity.lower() not in question_lower:
            continue
        if not _has_matched_file_fragment(project_matched_files, [entity]):
            missing_entities.append(entity)

    return _dedupe(missing_entities)


def _split_query_terms(search_query: str, defaults: list[str]) -> list[str]:
    if not search_query.strip():
        return defaults
    raw_terms = search_query.replace("，", ",").replace("、", ",").split(",")
    terms = [term.strip() for term in raw_terms if term.strip()]
    return terms or defaults


def _extract_error_module(question: str) -> str:
    markers = ["no module named", "ModuleNotFoundError: No module named"]
    lower_question = question.lower()
    for marker in markers:
        marker_lower = marker.lower()
        if marker_lower in lower_question:
            start = lower_question.find(marker_lower) + len(marker_lower)
            module_name = question[start:].strip(" :'\"。,.，")
            return module_name.split()[0].strip("'\"") if module_name else ""
    return ""


def _rewrite_terms_for_missing_entities(missing_entities: list[str]) -> list[str]:
    terms: list[str] = []
    for entity in missing_entities:
        entity_lower = entity.lower()
        if entity_lower in {"docker-compose.yml", "docker-compose.yaml"}:
            terms.extend([entity, "docker compose", "Dockerfile", "docker", "compose", "README"])
        elif entity_lower == ".env":
            terms.extend([".env", ".env.example", "API_KEY", "load_dotenv"])
        elif entity_lower == ".env.example":
            terms.extend([".env.example", ".env", "API_KEY", "load_dotenv"])
        elif entity_lower == "requirements.txt":
            terms.extend(["requirements.txt", "pip install", "import", "ModuleNotFoundError"])
        else:
            terms.append(entity)
    return _dedupe(terms)


def _referenced_project_files(state: EngineeringAssistantState) -> list[str]:
    question = state.get("user_question", "")
    question_lower = question.lower()
    files = [entity for entity in state.get("key_entities", []) if "." in entity]

    module_file_map = {
        "tests.eval_agent": "tests/eval_agent.py",
        "src.main": "src/main.py",
    }
    for module_name, file_path in module_file_map.items():
        if module_name in question_lower:
            files.append(file_path)

    expanded_files: list[str] = []
    for file_path in files:
        normalized = file_path.replace("\\", "/")
        expanded_files.append(normalized)
        if "/" not in normalized and normalized in {"state.py", "nodes.py", "workflow.py"}:
            expanded_files.append(f"src/graph/{normalized}")

    return _dedupe(expanded_files)


def _mentions_any(text: str, keywords: list[str]) -> bool:
    return _contains_any(text.lower(), keywords)


def _update_tool_state(
    state: EngineeringAssistantState,
    tool_name: str,
    title: str,
    content: str,
) -> EngineeringAssistantState:
    return {
        **state,
        "retrieved_context": _dedupe_context_sections(
            _append_context(state.get("retrieved_context", ""), title, content)
        ),
        "tool_history": [*state.get("tool_history", []), tool_name],
        "matched_files": _dedupe([*state.get("matched_files", []), *_extract_matched_files(content)]),
    }


def plan_task(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Classify the engineering support task from the user's question."""
    question = state["user_question"].lower()
    key_entities = extract_key_entities(state["user_question"])

    dependency_keywords = [
        "modulenotfounderror",
        "no module named",
        "pip",
        "requirements",
        "依赖",
        "安装包",
        "找不到模块",
        "没有这个模块",
    ]
    env_keywords = [
        "api key",
        "api_key",
        "openai_api_key",
        "deepseek_api_key",
        "vector_rag_chroma_dir",
        "vector_rag_collection_name",
        ".env",
        "environment variable",
        "环境变量",
        "密钥",
        "key 配置",
    ]
    startup_keywords = [
        "python -m",
        "启动",
        "运行项目",
        "run project",
        "无法启动",
        "cannot start",
        "怎么运行",
        "how to run",
        "入口",
        "entrypoint",
        "命令运行",
    ]
    structure_keywords = [
        "state.py",
        "nodes.py",
        "workflow.py",
        "目录结构",
        "directory structure",
        "文件作用",
        "file role",
        "file responsibility",
        "代码结构",
        "code structure",
        "模块职责",
        "项目结构",
        "project structure",
        "解释",
        "explain",
        "是什么",
    ]
    structure_file_keywords = ["state.py", "nodes.py", "workflow.py", "main.py"]
    log_keywords = [
        "traceback",
        "error",
        "exception",
        "报错日志",
        "stack trace",
        "错误栈",
        "异常栈",
        "报错信息",
    ]
    doc_keywords = [
        "readme",
        "文档",
        "document",
        "documentation",
        "说明",
        "使用说明",
        "怎么使用",
        "how to use",
        "如何运行",
        "如何启动",
        "架构说明",
        "运行方式",
        "项目介绍",
        "项目功能",
        "项目用途",
    ]
    relation_keywords = [
        "第一个 rag 项目",
        "第二个 agent 项目",
        "两个项目关系",
        "rag 项目和 agent 项目",
        "chroma 怎么复用",
        "向量库怎么接入",
    ]
    trace_keywords = [
        "执行轨迹",
        "tool_history",
        "matched_files",
        "query_history",
        "context_enough",
        "missing_entities",
        "调用了哪些工具",
        "为什么调用这些工具",
    ]

    has_module_error = _contains_any(
        question,
        [
            "modulenotfounderror",
            "no module named",
            "pip install",
            "缺少依赖",
            "包未安装",
            "找不到模块",
            "没有这个模块",
        ],
    )
    has_startup_intent = _contains_any(
        question,
        [
            "python -m",
            "tests.eval_agent",
            "运行失败",
            "启动失败",
            "无法启动",
            "入口",
            "运行入口",
            "如何运行",
            "从哪些入口排查",
            "跑不起来",
            "启动不了",
            "运行不了",
            "没反应",
            "怎么启动",
            "怎么运行",
            "跑起来",
            "启动失败",
        ],
    )
    has_env_intent = _contains_any(
        question,
        [
            "key",
            "api key",
            "api_key",
            "deepseek_api_key",
            "openai_api_key",
            ".env",
            "环境变量",
            "密钥",
            "读取不到 key",
            "配了 key",
        ],
    )
    has_general_architecture_intent = _contains_any(question, relation_keywords + trace_keywords)
    has_project_architecture_intent = _contains_any(
        question,
        [
            "v2 工作流",
            "evidence pipeline",
            "evidence 流程",
            "sqlite 会话恢复",
            "会话恢复",
            "哪些模块负责",
            "哪个模块负责",
            "模块职责",
        ],
    )

    if has_module_error:
        task_type = TASK_DEPENDENCY
    elif has_env_intent:
        task_type = TASK_ENV
    elif has_project_architecture_intent:
        task_type = TASK_STRUCTURE
    elif has_general_architecture_intent:
        task_type = TASK_GENERAL
    elif _contains_any(question, env_keywords):
        task_type = TASK_ENV
    elif _contains_any(question, doc_keywords):
        task_type = TASK_DOC_QA
    elif has_startup_intent:
        task_type = TASK_STARTUP
    elif _contains_any(question, dependency_keywords):
        task_type = TASK_DEPENDENCY
    elif _contains_any(question, startup_keywords):
        task_type = TASK_STARTUP
    elif _contains_any(question, structure_keywords) or (
        _contains_any(question, structure_file_keywords) and _contains_any(question, ["作用", "解释", "职责", "是什么"])
    ):
        task_type = TASK_STRUCTURE
    elif _contains_any(question, log_keywords):
        task_type = TASK_LOG
    else:
        task_type = TASK_GENERAL

    return {
        **state,
        "task_type": task_type,
        "retrieved_context": "",
        "knowledge_context": "",
        "vector_context": "",
        "tool_history": [],
        "matched_files": [],
        "vector_matched_files": [],
        "key_entities": key_entities,
        "missing_entities": [],
        "search_query": state.get("search_query", ""),
        "query_history": state.get("query_history", []),
        "retry_count": state.get("retry_count", 0),
        "max_retry": state.get("max_retry", 2),
        "context_enough": False,
    }


def route_tools(state: EngineeringAssistantState) -> str:
    """Return the next tool node name for conditional routing."""
    route_map = {
        TASK_STRUCTURE: "read_source_files",
        TASK_STARTUP: "scan_project",
        TASK_DEPENDENCY: "search_imports",
        TASK_ENV: "search_env_config",
        TASK_LOG: "retrieve_context",
        TASK_DOC_QA: "retrieve_context",
        TASK_GENERAL: "retrieve_context",
    }
    return route_map.get(state["task_type"], "retrieve_context")


def route_tools_node(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Pass-through graph node before conditional tool routing."""
    return state


def scan_project(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Scan project structure and startup-related files."""
    terms = _split_query_terms(state.get("search_query", ""), ["main.py", "requirements.txt", "README.md"])
    referenced_files = _referenced_project_files(state)
    search_sections = [f"### {term} 搜索结果\n{search_code_files(term)}" for term in terms]
    referenced_file_sections = [
        f"### 用户问题提到的文件：{file_path}\n{read_text_file(file_path)}"
        for file_path in referenced_files
    ]
    content = "\n\n".join(
        [
            "### 项目目录结构\n" + scan_project_tree("."),
            *search_sections,
            *referenced_file_sections,
            "### 启动入口文件\n" + read_text_file("src/main.py"),
            "### 依赖文件\n" + read_text_file("requirements.txt"),
            "### README 文件\n" + read_text_file("README.md"),
        ]
    )
    return _update_tool_state(state, "scan_project", "项目启动上下文", content)


def search_imports(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Search dependency and import-related project context."""
    terms = _split_query_terms(
        state.get("search_query", ""),
        ["requirements.txt", "import ", "from ", "langgraph"],
    )
    search_sections = [f"### {term} 搜索结果\n{search_code_files(term)}" for term in terms]
    content = "\n\n".join(
        [
            "### 依赖文件 requirements.txt\n" + read_text_file("requirements.txt"),
            *search_sections,
        ]
    )
    return _update_tool_state(state, "search_imports", "依赖与导入上下文", content)


def search_env_config(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Search environment variable and API key configuration context."""
    terms = _split_query_terms(
        state.get("search_query", ""),
        [
            ".env",
            "API_KEY",
            "load_dotenv",
            "OPENAI_API_KEY",
            "DEEPSEEK_API_KEY",
            "VECTOR_RAG_CHROMA_DIR",
            "VECTOR_RAG_COLLECTION_NAME",
            "config",
        ],
    )
    search_sections = [f"### {term} 搜索结果\n{search_code_files(term)}" for term in terms]
    content = "\n\n".join(
        [
            "### .env.example 文件\n" + read_text_file(".env.example"),
            *search_sections,
        ]
    )
    return _update_tool_state(state, "search_env_config", "环境变量与 API Key 上下文", content)


def read_source_files(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Read source files that define the LangGraph application structure."""
    default_files = [
        "src/graph/state.py",
        "src/graph/nodes.py",
        "src/graph/workflow.py",
        "src/main.py",
    ]
    query_files = [
        term if "/" in term else f"src/graph/{term}"
        for term in _split_query_terms(state.get("search_query", ""), [])
        if term.endswith(".py")
    ]
    files = _dedupe([*query_files, *default_files])
    content = "\n\n".join([scan_project_tree("."), *[read_text_file(file_path) for file_path in files]])
    return _update_tool_state(state, "read_source_files", "核心源码文件上下文", content)


def retrieve_context(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Fallback retrieval node for less specialized tasks or second-pass retrieval."""
    task_type = state["task_type"]
    query = state.get("search_query", "").strip() or state["user_question"].strip()
    content_map = {
        TASK_LOG: (
            "报错日志分析补充上下文：先定位 Traceback 最底部异常类型，再向上找到第一个属于本项目的文件路径和行号。\n\n"
            + search_code_files("Traceback")
        ),
        TASK_DOC_QA: (
            "README 文档：\n"
            + read_text_file("README.md")
            + "\n\nrequirements 依赖文件：\n"
            + read_text_file("requirements.txt")
        ),
        TASK_GENERAL: (
            "通用工程问题补充上下文：请先明确现象、复现步骤、运行命令、运行环境和最近变更。\n\n"
            + scan_project_tree(".")
            + "\n\nREADME 文档：\n"
            + read_text_file("README.md")
            + "\n\n核心图状态文件：\n"
            + read_text_file("src/graph/state.py")
            + "\n\n核心节点文件：\n"
            + read_text_file("src/graph/nodes.py")
            + "\n\n工作流文件：\n"
            + read_text_file("src/graph/workflow.py")
        ),
    }
    content = content_map.get(task_type)
    if content is None:
        content = "二次检索结果：\n" + search_code_files(query[:40]) if query else scan_project_tree(".")
    return _update_tool_state(state, "retrieve_context", "补充检索上下文", content)


def search_knowledge_base_node(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Supplement project evidence with local troubleshooting knowledge."""
    task_type = state["task_type"]
    if task_type not in KNOWLEDGE_TASKS and not state.get("missing_entities"):
        return state

    query_parts = [
        state.get("search_query", ""),
        state.get("user_question", ""),
        ", ".join(state.get("missing_entities", [])),
        task_type,
    ]
    query = " ".join(part for part in query_parts if part).strip()
    content = search_knowledge_base(query)
    updated_state = _update_tool_state(state, "search_knowledge_base", "知识库检索结果", content)
    return {
        **updated_state,
        "knowledge_context": _dedupe_context_sections(
            _append_context(state.get("knowledge_context", ""), "知识库检索结果", content)
        ),
    }


def _extract_vector_sources(vector_result: str) -> list[str]:
    sources: list[str] = []
    for line in vector_result.splitlines():
        if line.startswith("source:"):
            source = line.replace("source:", "", 1).strip()
            if source and source != "未知来源":
                sources.append(source)
    return _dedupe(sources)


def search_vector_knowledge_base_node(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Supplement with Chroma vector retrieval from the sibling RAG project."""
    task_type = state["task_type"]
    if task_type not in VECTOR_KNOWLEDGE_TASKS and not state.get("missing_entities"):
        return state

    query = state.get("search_query", "").strip() or state.get("user_question", "").strip()
    content = search_vector_knowledge_base(query, top_k=3)
    vector_sources = _extract_vector_sources(content)

    return {
        **state,
        "vector_context": _dedupe_context_sections(
            _append_context(state.get("vector_context", ""), "向量知识库检索结果", content)
        ),
        "vector_matched_files": _dedupe([*state.get("vector_matched_files", []), *vector_sources]),
        "matched_files": _dedupe([*state.get("matched_files", []), *vector_sources]),
        "tool_history": [*state.get("tool_history", []), "search_vector_knowledge_base"],
    }


def judge_context_enough(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Judge whether retrieved context is enough for answer generation."""
    context = state.get("retrieved_context", "")
    project_context = context.split("## 知识库检索结果", 1)[0]
    context_text = context.strip()
    project_context_lower = project_context.lower()
    insufficient_markers = [
        "未找到",
        "没有匹配",
        "文件不存在",
        "目录不存在",
        "not found",
        "no match",
    ]
    matched_files = state.get("matched_files", [])
    vector_matched_files = state.get("vector_matched_files", [])
    project_matched_files = [
        matched_file for matched_file in matched_files if matched_file not in vector_matched_files
    ]
    explicit_missing_entities = _explicit_missing_file_entities(
        state.get("user_question", ""),
        project_matched_files,
    )
    if _asks_about_missing_docker_file(state.get("user_question", ""), project_matched_files):
        return {
            **state,
            "context_enough": False,
            "missing_entities": _dedupe([*state.get("missing_entities", []), *explicit_missing_entities]),
        }
    if _asks_about_missing_config_file(state.get("user_question", ""), project_matched_files):
        return {
            **state,
            "context_enough": False,
            "missing_entities": _dedupe([*state.get("missing_entities", []), *explicit_missing_entities]),
        }
    has_insufficient_marker = any(marker in project_context_lower for marker in insufficient_markers)
    key_entities = state.get("key_entities", [])
    missing_entities = [
        entity for entity in key_entities if not _entity_is_matched(entity, context, project_matched_files)
    ]
    missing_entities = _dedupe([*missing_entities, *explicit_missing_entities])

    if missing_entities:
        return {**state, "context_enough": False, "missing_entities": missing_entities}

    if state.get("task_type") == TASK_DEPENDENCY and _has_matched_file_fragment(
        project_matched_files,
        [
            "requirements.txt",
            "src/",
            "data/knowledge_base/python_env_notes.md",
            "data/knowledge_base/troubleshooting_notes.md",
        ],
    ):
        return {**state, "context_enough": True, "missing_entities": missing_entities}

    if state.get("task_type") == TASK_ENV and _has_matched_file_fragment(
        project_matched_files,
        [
            ".env.example",
            "readme.md",
            "src/llm/client.py",
            "src/tools/vector_rag_tool.py",
            "config",
            "settings",
        ],
    ):
        return {**state, "context_enough": True, "missing_entities": missing_entities}

    if state.get("task_type") == TASK_STARTUP and _has_matched_file_fragment(
        project_matched_files,
        ["src/main.py", "main.py", "readme.md", "tests/eval_agent.py", "requirements.txt"],
    ):
        return {**state, "context_enough": True, "missing_entities": missing_entities}

    if state.get("task_type") == TASK_DOC_QA and _has_matched_file_fragment(
        project_matched_files,
        ["readme.md", "docs/", "requirements.txt"],
    ):
        return {**state, "context_enough": True, "missing_entities": missing_entities}

    if state.get("task_type") == TASK_GENERAL and _has_matched_file_fragment(
        project_matched_files,
        ["readme.md", "docs/", "src/graph/nodes.py", "src/graph/state.py", "src/graph/workflow.py"],
    ):
        return {**state, "context_enough": True, "missing_entities": missing_entities}

    if state.get("task_type") == TASK_STRUCTURE and key_entities:
        missing_entities = [
            entity
            for entity in key_entities
            if not _source_file_entity_is_matched(entity, context, project_matched_files)
        ]
        context_enough = bool(context_text and project_matched_files and not missing_entities)
        return {**state, "context_enough": context_enough, "missing_entities": missing_entities}

    if key_entities:
        context_enough = bool(context_text and project_matched_files and not missing_entities)
        return {**state, "context_enough": context_enough, "missing_entities": missing_entities}

    context_enough = bool(context_text and matched_files and not has_insufficient_marker)
    return {**state, "context_enough": context_enough, "missing_entities": missing_entities}


def route_after_judge(state: EngineeringAssistantState) -> str:
    """Route to analysis or query rewriting for another retrieval pass."""
    if state.get("context_enough"):
        return "analyze_problem"
    if state.get("retry_count", 0) >= state.get("max_retry", 2):
        return "analyze_problem"
    return "rewrite_query"


def rewrite_query(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Rewrite the search query when the retrieved context is not enough."""
    task_type = state["task_type"]
    question = state["user_question"]
    error_module = _extract_error_module(question)
    missing_entities = state.get("missing_entities", [])

    if missing_entities:
        terms = _rewrite_terms_for_missing_entities(missing_entities)
    else:
        query_map = {
            TASK_DEPENDENCY: ["requirements", "import", "ModuleNotFoundError", "No module named", error_module],
            TASK_ENV: [".env", "API_KEY", "load_dotenv", "OPENAI_API_KEY", "DEEPSEEK_API_KEY"],
            TASK_STRUCTURE: ["state.py", "nodes.py", "workflow.py", "main.py"],
            TASK_STARTUP: ["README", "main.py", "python -m", "requirements"],
            TASK_LOG: ["Traceback", "Error", "Exception", error_module],
            TASK_DOC_QA: ["README", "运行方式", "架构", "V0.4"],
            TASK_GENERAL: ["README", "main.py", "requirements", "src"],
        }
        terms = [term for term in query_map.get(task_type, query_map[TASK_GENERAL]) if term]

    search_query = ", ".join(_dedupe(terms))
    retry_count = state.get("retry_count", 0) + 1
    query_history = _dedupe([*state.get("query_history", []), search_query])

    return {
        **state,
        "search_query": search_query,
        "query_history": query_history,
        "retry_count": retry_count,
        "retrieved_context": "",
        "matched_files": [],
        "context_enough": False,
    }


def analyze_problem(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Analyze likely causes based on task type and routed tool context."""
    task_type = state["task_type"]
    question = state["user_question"]
    context = state["retrieved_context"]
    tools = ", ".join(state.get("tool_history", [])) or "未调用工具"
    files = ", ".join(state.get("matched_files", [])) or "暂无明确命中文件"
    queries = " -> ".join(state.get("query_history", [])) or "未触发查询改写"
    missing_entities = ", ".join(state.get("missing_entities", [])) or "无"
    evidence_warning = ""
    if state.get("missing_entities"):
        evidence_warning = (
            "证据不足提示：用户问题中明确提到的关键实体未在当前项目证据中命中，"
            "不能直接判断这些文件或实体的具体问题，只能基于现有项目结构给出排查建议。\n"
        )

    analysis_map = {
        TASK_DEPENDENCY: (
            "根据实际文件内容判断，当前应重点核对 `requirements.txt` 与源码 import/from 命中结果。"
            "如果依赖文件已有相关包但仍报错，优先怀疑 pip 和 python 不属于同一环境。"
        ),
        TASK_ENV: (
            "根据实际文件内容判断，应重点查看 `.env.example` 是否存在、变量名是否被代码读取、"
            "以及项目是否出现 `load_dotenv`。如果没有加载逻辑，本地 `.env` 可能不会自动生效。"
        ),
        TASK_STARTUP: (
            "根据实际文件内容判断，项目入口是 `src/main.py`，并且包结构支持从项目根目录执行 `python -m src.main`。"
            "启动失败时应优先检查当前目录、依赖安装环境和入口模块路径。"
        ),
        TASK_STRUCTURE: (
            "根据实际文件内容判断，`state.py` 定义状态字段，`nodes.py` 定义任务分类、工具节点、判断节点和回答节点，"
            "`workflow.py` 使用条件边编排动态路由，`main.py` 负责命令行交互。"
        ),
        TASK_LOG: (
            "当前日志类问题先走补充检索。分析时应先看异常类型和项目内行号，再决定进入依赖、环境变量或启动问题分支。"
        ),
        TASK_DOC_QA: (
            "当前文档类问题以 README 实际内容为主要依据，并需要对照源码入口确认运行方式没有过期。"
        ),
        TASK_GENERAL: (
            "当前问题尚未命中特定专项。应先补充运行命令、错误输出、当前目录和最近变更，再选择更具体的工具路由。"
        ),
    }

    analysis = (
        f"任务类型判断为：{task_type}\n"
        f"用户问题：{question}\n"
        f"工具调用：{tools}\n"
        f"命中文件：{files}\n"
        f"缺失关键实体：{missing_entities}\n"
        f"查询历史：{queries}\n"
        f"重试次数：{state.get('retry_count', 0)}/{state.get('max_retry', 2)}\n"
        f"上下文是否足够：{state.get('context_enough')}\n"
        f"{evidence_warning}"
        f"具体分析：{analysis_map.get(task_type, analysis_map[TASK_GENERAL])}\n"
        f"分析依据摘要：\n{_context_preview(context, max_lines=24)}"
    )
    return {**state, "analysis": analysis}


def generate_answer(state: EngineeringAssistantState) -> EngineeringAssistantState:
    """Generate a task-specific answer with tool routing evidence."""
    task_type = state["task_type"]
    context = state["retrieved_context"]
    knowledge_context = state.get("knowledge_context", "")
    vector_context = state.get("vector_context", "")
    tools = state.get("tool_history", [])
    matched_files = state.get("matched_files", [])
    vector_matched_files = state.get("vector_matched_files", [])
    query_history = state.get("query_history", [])
    retry_count = state.get("retry_count", 0)
    missing_entities = state.get("missing_entities", [])
    missing_notice = ""
    if missing_entities:
        missing_notice = (
            "证据不足说明：\n"
            f"- 当前项目中没有找到这些关键文件/实体：{', '.join(missing_entities)}。\n"
            "- 因此不能直接判断这些文件的具体问题，也不会假装已经分析了它们的内容。\n"
            "- 下面只能给出基于现有项目结构和命中文件的排查建议。\n\n"
        )

    answer_map = {
        TASK_DEPENDENCY: (
            "建议处理步骤：\n"
            "1. 查看 `requirements.txt` 是否包含报错模块对应依赖。\n"
            "2. 执行 `python -m pip install -r requirements.txt`，确保安装到当前解释器。\n"
            "3. 用 `python -m pip --version` 和 `python -c \"import sys; print(sys.executable)\"` 核对环境。\n"
            "4. 结合 import/from 命中内容检查导入路径和包名是否一致。"
        ),
        TASK_ENV: (
            "建议处理步骤：\n"
            "1. 参考 `.env.example` 创建本地 `.env`。\n"
            "2. 核对变量名是否与代码搜索命中完全一致。\n"
            "3. 如果没有 `load_dotenv` 命中，需要补充加载逻辑，或改用系统环境变量注入。\n"
            "4. 只验证变量是否存在，不要打印 API Key 原文。"
        ),
        TASK_STARTUP: (
            "建议处理步骤：\n"
            "1. 进入 `agentic_engineering_assistant` 项目根目录。\n"
            "2. 安装依赖：`python -m pip install -r requirements.txt`。\n"
            "3. 启动项目：`python -m src.main`。\n"
            "4. 若找不到 `src`，检查当前目录；若缺少 `langgraph`，检查依赖安装环境。"
        ),
        TASK_STRUCTURE: (
            "当前文件实际作用：\n"
            "1. `src/graph/state.py`：定义 LangGraph 状态字段，包括工具历史、命中文件和上下文是否足够。\n"
            "2. `src/graph/nodes.py`：定义分类节点、路由函数、工具节点、上下文判断节点、分析节点和回答节点。\n"
            "3. `src/graph/workflow.py`：通过 `add_conditional_edges` 根据任务类型动态选择工具节点。\n"
            "4. `src/main.py`：命令行入口，初始化状态并打印任务类型、分析过程和最终回答。"
        ),
        TASK_LOG: (
            "建议处理步骤：\n"
            "1. 先看 Traceback 最后一行异常类型。\n"
            "2. 再向上定位第一个项目内文件和行号。\n"
            "3. 如果上下文不足，补充完整日志后再判断是依赖、配置还是启动问题。"
        ),
        TASK_DOC_QA: (
            "建议回答方式：\n"
            "1. 优先引用 README 实际内容。\n"
            "2. 对运行命令类问题，同时核对 `src/main.py` 和 `requirements.txt`。\n"
            "3. 当前项目仍使用 `python -m src.main` 启动。"
        ),
        TASK_GENERAL: (
            "建议处理步骤：\n"
            "1. 补充运行命令、完整输出和最近变更。\n"
            "2. 再根据新信息选择依赖、环境变量、启动、结构或日志分析分支。\n"
            "3. 必要时继续扩展工具节点，让 Agent 获取更具体的项目证据。"
        ),
    }

    rule_answer = f"{missing_notice}{answer_map.get(task_type, answer_map[TASK_GENERAL])}"
    debug_info = (
        f"工具调用记录：{', '.join(tools) if tools else '未调用工具'}\n"
        f"命中文件：{', '.join(matched_files) if matched_files else '暂无明确命中文件'}\n"
        f"向量知识库命中文件：{', '.join(vector_matched_files) if vector_matched_files else '暂无向量知识库命中文件'}\n"
        f"missing_entities：{', '.join(missing_entities) if missing_entities else '无'}\n"
        f"查询历史：{' -> '.join(query_history) if query_history else '未触发查询改写'}\n"
        f"是否触发重试：{'是' if retry_count > 0 else '否'}\n"
        f"重试次数：{retry_count}/{state.get('max_retry', 2)}\n"
        f"当前上下文是否足够：{state.get('context_enough')}\n"
        f"分析依据：\n{_context_preview(context, max_lines=26)}\n"
        f"知识库检索结果：\n{_context_preview(knowledge_context, max_lines=18) if knowledge_context else '未调用知识库或无知识库命中'}\n"
        f"向量知识库召回结果：\n{_context_preview(vector_context, max_lines=18) if vector_context else '未调用向量知识库或无向量召回'}"
    )

    prompt = f"""
请基于以下证据生成一份工程排障分析报告。

必须遵守：
1. 只能基于给定上下文回答，不允许编造不存在的文件、日志、配置或运行结果。
2. 如果 missing_entities 不为空，必须明确说明哪些关键文件/实体没有找到。
3. 如果 context_enough=False，必须说明证据不足，不能假装已经分析了不存在的文件。
4. 回答必须包含以下小节：
   一、问题判断
   二、分析依据
   三、可能原因
   四、建议处理步骤
   五、验证命令或验证方式
   六、证据不足说明（如果有）

用户问题：
{state["user_question"]}

任务类型：
{task_type}

工具调用记录：
{", ".join(tools) if tools else "未调用工具"}

命中文件：
{", ".join(matched_files) if matched_files else "暂无明确命中文件"}

向量知识库命中文件：
{", ".join(vector_matched_files) if vector_matched_files else "暂无向量知识库命中文件"}

missing_entities：
{", ".join(missing_entities) if missing_entities else "无"}

context_enough：
{state.get("context_enough")}

query_history：
{" -> ".join(query_history) if query_history else "未触发查询改写"}

已有分析：
{state.get("analysis", "")}

retrieved_context：
{_context_preview(context, max_lines=120)}

知识库检索结果：
{_context_preview(knowledge_context, max_lines=80) if knowledge_context else "未调用知识库或无知识库命中"}

向量知识库召回结果：
{_context_preview(vector_context, max_lines=80) if vector_context else "未调用向量知识库或无向量召回"}

请注意区分：
- 当前项目文件证据来自 retrieved_context 和 matched_files，代表当前项目事实。
- 知识库检索结果只代表经验性建议，不能当作当前项目中真实存在的文件或配置。
- 向量知识库召回结果来自第一个 RAG 项目的 Chroma 外部资料，只能作为补充参考，不能替代当前项目文件证据。
- 如果当前项目缺失关键实体，必须明确说明不能直接分析该文件。
""".strip()

    llm_answer = call_llm(prompt)
    if llm_answer.startswith("LLM_ERROR:"):
        final_answer = (
            f"LLM 调用失败，已使用规则模式生成回答。\n"
            f"失败原因：{llm_answer.replace('LLM_ERROR:', '').strip()}\n\n"
            f"{rule_answer}\n\n"
            f"{debug_info}"
        )
    else:
        final_answer = f"{llm_answer}\n\n{debug_info}"

    return {**state, "final_answer": final_answer}
