import re
from pathlib import Path


SUPPORTED_SUFFIXES = {".md", ".txt"}
MAX_RESULTS = 60


def _split_keywords(query: str) -> list[str]:
    raw_terms = re.split(r"[\s,，、;；:：]+", query)
    keywords = [term.strip().lower() for term in raw_terms if len(term.strip()) >= 2]
    return list(dict.fromkeys(keywords))


def search_knowledge_base(query: str, kb_dir: str = "data/knowledge_base") -> str:
    """Search local markdown/txt troubleshooting notes with simple keywords."""
    project_root = Path.cwd().resolve()
    knowledge_dir = (project_root / kb_dir).resolve()

    if project_root not in [knowledge_dir, *knowledge_dir.parents]:
        return f"错误：只能检索当前项目目录下的知识库：{project_root}"

    if not knowledge_dir.exists() or not knowledge_dir.is_dir():
        return f"知识库目录不存在：{kb_dir}"

    keywords = _split_keywords(query)
    if not keywords:
        return "知识库中未找到相关内容：查询关键词为空"

    results: list[str] = []
    for path in sorted(knowledge_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue

        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue

        if not any(line.strip() for line in lines):
            continue

        for line_number, line in enumerate(lines, start=1):
            line_lower = line.lower()
            if any(keyword in line_lower for keyword in keywords):
                relative_path = path.relative_to(project_root).as_posix()
                results.append(f"{relative_path}:{line_number}: {line.strip()}")
                if len(results) >= MAX_RESULTS:
                    return "知识库命中内容：\n" + "\n".join(results) + f"\n... 已达到最多 {MAX_RESULTS} 条命中，结果已截断。"

    if not results:
        return "知识库中未找到相关内容"

    return "知识库命中内容：\n" + "\n".join(results)
