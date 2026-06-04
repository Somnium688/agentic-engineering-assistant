from pathlib import Path


IGNORED_DIRS = {
    ".git",
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "chroma_db",
    "data/chroma",
}


def _is_ignored(path: Path, project_root: Path) -> bool:
    relative_path = path.relative_to(project_root)
    parts = set(relative_path.parts)
    relative_text = relative_path.as_posix()
    return bool(parts & IGNORED_DIRS) or relative_text in IGNORED_DIRS


def scan_project_tree(root_dir: str = ".") -> str:
    """Scan the current project directory and return a readable tree string."""
    project_root = Path.cwd().resolve()
    requested_root = (project_root / root_dir).resolve()

    if project_root not in [requested_root, *requested_root.parents]:
        return f"错误：只能扫描当前项目目录下的路径：{project_root}"

    if not requested_root.exists():
        return f"错误：目录不存在：{root_dir}"

    if not requested_root.is_dir():
        return f"错误：目标不是目录：{root_dir}"

    lines = [requested_root.name + "/"]

    def walk_dir(directory: Path, prefix: str = "") -> None:
        children = sorted(
            [child for child in directory.iterdir() if not _is_ignored(child, project_root)],
            key=lambda item: (not item.is_dir(), item.name.lower()),
        )
        for index, child in enumerate(children):
            connector = "`-- " if index == len(children) - 1 else "|-- "
            lines.append(f"{prefix}{connector}{child.name}{'/' if child.is_dir() else ''}")
            if child.is_dir():
                next_prefix = prefix + ("    " if index == len(children) - 1 else "|   ")
                walk_dir(child, next_prefix)

    walk_dir(requested_root)
    return "\n".join(lines)
