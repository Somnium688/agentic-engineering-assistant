from pathlib import Path
from functools import lru_cache
from typing import Any


DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CHROMA_DIR = WORKSPACE_ROOT / "rag_agent_knowledge_assistant" / "data" / "chroma"


def _load_dotenv_if_available() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        return


def _configure_offline_embedding_env() -> None:
    import os

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")


def _embedding_model_config() -> tuple[str, str]:
    import os

    _load_dotenv_if_available()
    model_name = (
        os.getenv("EMBEDDING_MODEL_NAME", "").strip()
        or os.getenv("EMBEDDING_MODEL", "").strip()
        or DEFAULT_EMBEDDING_MODEL
    )
    local_path = os.getenv("EMBEDDING_MODEL_LOCAL_PATH", "").strip()
    return model_name, local_path


def _collection_name_from_env() -> str:
    import os

    _load_dotenv_if_available()
    return os.getenv("VECTOR_RAG_COLLECTION_NAME", "").strip()


def _candidate_chroma_dirs(persist_dir: str | None = None) -> list[Path]:
    import os

    _load_dotenv_if_available()
    candidates: list[Path] = []

    env_dir = os.getenv("VECTOR_RAG_CHROMA_DIR", "").strip()
    if persist_dir:
        candidates.append(Path(persist_dir))
    if env_dir:
        candidates.append(Path(env_dir))

    candidates.extend(
        [
            WORKSPACE_ROOT / "rag_agent_knowledge_assistant" / "data" / "chroma",
            WORKSPACE_ROOT / "rag_agent_knowledge_assistant" / "chroma_db",
            WORKSPACE_ROOT / "chroma_db",
            PROJECT_ROOT / "chroma_db",
            PROJECT_ROOT / "data" / "chroma",
        ]
    )

    resolved_candidates: list[Path] = []
    for candidate in candidates:
        resolved = (PROJECT_ROOT / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()
        if resolved not in resolved_candidates:
            resolved_candidates.append(resolved)
    return resolved_candidates


def _find_chroma_dir(persist_dir: str | None = None) -> tuple[Path | None, list[Path]]:
    candidates = _candidate_chroma_dirs(persist_dir)
    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate, candidates
    return None, candidates


def _load_chroma_class() -> tuple[Any | None, str]:
    try:
        from langchain_chroma import Chroma

        return Chroma, ""
    except ImportError:
        pass

    try:
        from langchain_community.vectorstores import Chroma

        return Chroma, ""
    except ImportError as exc:
        return None, (
            "缺少 Chroma / LangChain 相关依赖。请安装 requirements.txt 中的 "
            "chromadb、langchain、langchain-community、langchain-chroma。"
            f" 原始错误：{exc}"
        )


@lru_cache(maxsize=4)
def _load_embeddings_cached(model_ref: str) -> tuple[Any | None, str]:
    try:
        from langchain_huggingface import HuggingFaceEmbeddings
    except ImportError:
        try:
            from langchain_community.embeddings import HuggingFaceEmbeddings
        except ImportError as exc:
            return None, (
                "缺少 sentence-transformers 或 HuggingFace embedding 依赖。"
                f"请安装 requirements.txt。原始错误：{exc}"
            )

    try:
        return (
            HuggingFaceEmbeddings(
                model_name=model_ref,
                model_kwargs={"local_files_only": True},
            ),
            "",
        )
    except Exception as exc:
        return None, (
            "未找到本地 embedding 模型缓存，请先在第一个 RAG 项目中确认模型缓存，"
            "或配置 EMBEDDING_MODEL_LOCAL_PATH。\n"
            f"当前模型配置：{model_ref}\n"
            f"加载 embedding 模型失败：{exc}"
        )


def _load_embeddings() -> tuple[Any | None, str]:
    _configure_offline_embedding_env()
    model_name, local_path = _embedding_model_config()

    model_ref = model_name
    if local_path:
        local_model_path = Path(local_path).resolve()
        if not local_model_path.exists():
            return None, (
                "未找到本地 embedding 模型缓存，请先在第一个 RAG 项目中确认模型缓存，"
                "或配置 EMBEDDING_MODEL_LOCAL_PATH。\n"
                f"当前 EMBEDDING_MODEL_LOCAL_PATH：{local_model_path}"
            )
        model_ref = str(local_model_path)

    return _load_embeddings_cached(model_ref)


@lru_cache(maxsize=8)
def _diagnose_collections(chroma_dir: Path) -> tuple[str | None, int, str, str]:
    try:
        import chromadb
    except ImportError as exc:
        return None, 0, "", f"缺少 chromadb 依赖。请安装 requirements.txt。原始错误：{exc}"

    configured_collection = _collection_name_from_env()
    client = chromadb.PersistentClient(path=str(chroma_dir))
    collections = client.list_collections()

    if not collections:
        return None, 0, "未发现任何 collection。", ""

    diagnostics: list[str] = []
    first_non_empty_name = ""
    first_non_empty_count = 0

    for collection_item in collections:
        collection_name = collection_item.name if hasattr(collection_item, "name") else str(collection_item)
        collection = client.get_collection(collection_name)
        count = collection.count()
        diagnostics.append(f"- {collection_name}: count={count}")
        if count > 0 and not first_non_empty_name:
            first_non_empty_name = collection_name
            first_non_empty_count = count

    if configured_collection:
        try:
            collection = client.get_collection(configured_collection)
            count = collection.count()
        except Exception as exc:
            return (
                None,
                0,
                "\n".join(diagnostics),
                f"已配置 VECTOR_RAG_COLLECTION_NAME={configured_collection}，但打开该 collection 失败：{exc}",
            )
        return configured_collection, count, "\n".join(diagnostics), ""

    if first_non_empty_name:
        return first_non_empty_name, first_non_empty_count, "\n".join(diagnostics), ""

    return (
        None,
        0,
        "\n".join(diagnostics),
        "Chroma 向量库存在，但没有发现非空 collection，请检查第一个 RAG 项目的知识库构建脚本。",
    )


def _embedding_model_ref() -> tuple[str | None, str]:
    model_name, local_path = _embedding_model_config()
    if local_path:
        local_model_path = Path(local_path).resolve()
        if not local_model_path.exists():
            return None, (
                "未找到本地 embedding 模型缓存，请先在第一个 RAG 项目中确认模型缓存，"
                "或配置 EMBEDDING_MODEL_LOCAL_PATH。\n"
                f"当前 EMBEDDING_MODEL_LOCAL_PATH：{local_model_path}"
            )
        return str(local_model_path), ""
    return model_name, ""


@lru_cache(maxsize=8)
def _load_vectorstore_cached(chroma_dir: str, collection_name: str, model_ref: str) -> tuple[Any | None, str]:
    _configure_offline_embedding_env()
    Chroma, chroma_error = _load_chroma_class()
    if Chroma is None:
        return None, chroma_error

    embeddings, embedding_error = _load_embeddings_cached(model_ref)
    if embeddings is None:
        return None, embedding_error

    try:
        return (
            Chroma(
                persist_directory=chroma_dir,
                collection_name=collection_name,
                embedding_function=embeddings,
            ),
            "",
        )
    except Exception as exc:
        return None, f"初始化 Chroma vectorstore 失败：{exc}"


def _format_document(index: int, document: Any, score: float | None = None) -> str:
    metadata = getattr(document, "metadata", {}) or {}
    content = getattr(document, "page_content", "") or ""
    source = metadata.get("source") or metadata.get("file_path") or metadata.get("path") or "未知来源"
    snippet = content.strip().replace("\r\n", "\n")
    if len(snippet) > 800:
        snippet = snippet[:800] + "\n... 片段已截断"

    return (
        f"命中文档 {index}\n"
        f"source: {source}\n"
        f"score: {score if score is not None else 'N/A'}\n"
        f"metadata: {metadata}\n"
        f"文档片段:\n{snippet}"
    )


def search_vector_knowledge_base(
    query: str,
    top_k: int = 3,
    persist_dir: str | None = None,
) -> str:
    """Search the sibling RAG project's Chroma vector knowledge base."""
    query = query.strip()
    if not query:
        return "向量知识库检索失败：query 不能为空。"

    chroma_dir, tried_paths = _find_chroma_dir(persist_dir)
    if chroma_dir is None:
        tried_text = "\n".join(f"- {path}" for path in tried_paths)
        return (
            "未找到 Chroma 向量库，请先运行第一个 RAG 项目的知识库构建脚本。\n"
            "已尝试以下路径：\n"
            f"{tried_text}"
        )

    try:
        collection_name, collection_count, collection_diagnostics, collection_error = _diagnose_collections(chroma_dir)
    except Exception as exc:
        return f"向量知识库检索失败：Chroma collection 诊断失败：{exc}"

    diagnostics_header = (
        "向量知识库检索诊断\n"
        f"persist_dir: {chroma_dir}\n"
        f"collection_name: {collection_name or '未选择'}\n"
        f"collection_count: {collection_count}\n"
        f"query: {query}\n"
        f"top_k: {top_k}\n"
        "collection 诊断:\n"
        f"{collection_diagnostics}\n"
    )

    if collection_name is None:
        return diagnostics_header + "\n" + collection_error

    model_ref, model_ref_error = _embedding_model_ref()
    if model_ref is None:
        return f"{diagnostics_header}\n向量知识库检索失败：{model_ref_error}"

    vectorstore, vectorstore_error = _load_vectorstore_cached(
        str(chroma_dir),
        collection_name,
        model_ref,
    )
    if vectorstore is None:
        return f"{diagnostics_header}\n向量知识库检索失败：{vectorstore_error}"

    try:
        documents_with_scores = vectorstore.similarity_search_with_score(query, k=top_k)
    except Exception as exc:
        return f"{diagnostics_header}\n向量知识库检索失败：{exc}"

    if not documents_with_scores:
        return diagnostics_header + "\n向量知识库检索结果：未找到相关内容。"

    formatted_documents = "\n\n---\n\n".join(
        _format_document(index, document, score)
        for index, (document, score) in enumerate(documents_with_scores, start=1)
    )
    return diagnostics_header + "\n向量知识库检索结果\n\n" + formatted_documents
