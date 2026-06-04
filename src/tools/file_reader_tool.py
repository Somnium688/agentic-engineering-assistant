from pathlib import Path


MAX_LINES = 200


def read_text_file(file_path: str) -> str:
    """Read a text file under the current project with a basic safety guard."""
    project_root = Path.cwd().resolve()
    requested_file = (project_root / file_path).resolve()

    if project_root not in [requested_file, *requested_file.parents]:
        return f"错误：只能读取当前项目目录下的文件：{project_root}"

    if not requested_file.exists():
        return f"错误：文件不存在：{file_path}"

    if not requested_file.is_file():
        return f"错误：目标不是文件：{file_path}"

    try:
        lines = requested_file.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        try:
            lines = requested_file.read_text(encoding="utf-8-sig").splitlines()
        except UnicodeDecodeError:
            return f"错误：文件不是可读取的 UTF-8 文本文件：{file_path}"

    displayed_lines = lines[:MAX_LINES]
    numbered_content = "\n".join(
        f"{line_number:>4}: {line}" for line_number, line in enumerate(displayed_lines, start=1)
    )

    if len(lines) > MAX_LINES:
        numbered_content += f"\n... 文件超过 {MAX_LINES} 行，仅显示前 {MAX_LINES} 行。"

    return f"文件：{requested_file.relative_to(project_root).as_posix()}\n{numbered_content}"
