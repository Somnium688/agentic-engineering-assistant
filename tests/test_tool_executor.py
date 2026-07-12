from uuid import uuid4

from src.tools.executor import execute_tool


def test_tool_success_empty_and_failed_statuses() -> None:
    success = execute_tool("read_text_file", {"file_path": "requirements.txt"})
    empty = execute_tool("search_code_files", {"keyword": f"missing-v2-{uuid4().hex}"})
    failed = execute_tool("read_text_file", {"file_path": "missing-v2-file.txt"})
    assert success["status"] == "success"
    assert empty["status"] == "empty"
    assert failed["status"] == "failed"
    assert failed["error"] is not None


def test_duplicate_tool_and_parameters_are_skipped() -> None:
    first = execute_tool("read_text_file", {"file_path": "requirements.txt"})
    second = execute_tool("read_text_file", {"file_path": "requirements.txt"}, [first])
    assert second["status"] == "skipped"


def test_path_traversal_is_still_blocked() -> None:
    result = execute_tool("read_text_file", {"file_path": "../outside.txt"})
    assert result["status"] == "failed"


def test_error_result_has_no_matched_sources() -> None:
    result = execute_tool("read_text_file", {"file_path": "missing-v2-file.txt"})
    assert result["status"] == "failed"
    assert result["matched_sources"] == []
