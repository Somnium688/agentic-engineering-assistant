from pathlib import Path


IGNORED_DIRS = {
    ".git", ".pytest_cache", ".venv", "__pycache__", "chroma_db",
    "outputs", "eval_results",
}
IGNORED_PREFIXES = {"docs/upgrade_v2"}
TEXT_SUFFIXES = {".py", ".md", ".txt", ".example"}
TEXT_FILENAMES = {"requirements.txt", ".env.example"}
MAX_MATCHES = 80


def _should_skip(path: Path) -> bool:
    normalized = path.as_posix().strip("/")
    return bool(set(path.parts) & IGNORED_DIRS) or any(
        normalized == prefix or normalized.startswith(prefix + "/")
        for prefix in IGNORED_PREFIXES
    )


def _is_text_file(path: Path) -> bool:
    return path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_FILENAMES


def search_code_files(keyword: str, root_dir: str = ".") -> str:
    """Search text files under the current project for a keyword."""
    keyword = keyword.strip()
    if not keyword:
        return "错误：搜索关键词不能为空。"

    project_root = Path.cwd().resolve()
    requested_root = (project_root / root_dir).resolve()

    if project_root not in [requested_root, *requested_root.parents]:
        return f"错误：只能搜索当前项目目录下的路径：{project_root}"

    if not requested_root.exists():
        return f"错误：目录不存在：{root_dir}"

    matches: list[str] = []
    keyword_lower = keyword.lower()

    for path in sorted(requested_root.rglob("*")):
        if not path.is_file() or _should_skip(path.relative_to(project_root)) or not _is_text_file(path):
            continue

        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            try:
                lines = path.read_text(encoding="utf-8-sig").splitlines()
            except UnicodeDecodeError:
                continue

        for line_number, line in enumerate(lines, start=1):
            if keyword_lower in line.lower():
                relative_path = path.relative_to(project_root).as_posix()
                matches.append(f"{relative_path}:{line_number}: {line.strip()}")
                if len(matches) >= MAX_MATCHES:
                    return "命中内容：\n" + "\n".join(matches) + f"\n... 已达到最多 {MAX_MATCHES} 条命中，结果已截断。"

    if not matches:
        return f"未找到关键词：{keyword}"

    return "命中内容：\n" + "\n".join(matches)
