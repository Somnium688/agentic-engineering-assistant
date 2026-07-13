from src.evidence import filter_evidence, normalize_and_deduplicate_evidence, rank_evidence
from src.evidence.validation import validate_answer_evidence
from src.retrieval import tool_result_to_evidence
from src.tools.executor import execute_tool


def _result(tool_name: str, content: str, parameters: dict | None = None) -> dict:
    return {
        "tool_name": tool_name, "parameters": parameters or {}, "status": "success",
        "content": content, "matched_sources": [], "error": None,
        "started_at": "", "finished_at": "", "duration_ms": 0.0,
    }


def test_multi_file_code_search_creates_source_local_evidence() -> None:
    evidence = tool_result_to_evidence(_result(
        "search_code_files",
        "命中内容：\nsrc/a.py:3: shared = True\nsrc/a.py:4: use(shared)\nsrc/b.py:8: shared = True",
    ))

    assert len(evidence) == 2
    assert [(item["source"], item["locator"]) for item in evidence] == [
        ("src/a.py", "lines:3-4"), ("src/b.py", "line:8"),
    ]
    assert all(item["locator"] for item in evidence)
    assert "src/b.py" not in evidence[0]["content"]
    assert "8:" not in evidence[0]["content"]
    assert "3:" not in evidence[1]["content"]


def test_atomic_fragments_with_same_text_do_not_merge_across_files() -> None:
    evidence = tool_result_to_evidence(_result(
        "search_code_files",
        "命中内容：\nsrc/a.py:3: same call()\nsrc/b.py:8: same call()",
    ))
    normalized = normalize_and_deduplicate_evidence(evidence)

    assert len(normalized) == 2
    assert {item["source"] for item in normalized} == {"src/a.py", "src/b.py"}


def test_read_text_file_is_split_into_locatable_single_source_chunks() -> None:
    lines = "\n".join(f"{line:>4}: value_{line}" for line in range(1, 46))
    evidence = tool_result_to_evidence(_result("read_text_file", f"文件：src/large.py\n{lines}"))

    assert len(evidence) == 2
    assert {item["source"] for item in evidence} == {"src/large.py"}
    assert [item["locator"] for item in evidence] == ["lines:1-40", "lines:41-45"]
    assert "value_41" not in evidence[0]["content"]
    assert "value_40" not in evidence[1]["content"]


def test_code_search_excludes_generated_and_upgrade_directories(tmp_path, monkeypatch) -> None:
    included = tmp_path / "src" / "active.py"
    excluded = [
        tmp_path / "docs" / "upgrade_v2" / "old.md",
        tmp_path / "outputs" / "report.txt",
        tmp_path / "eval_results" / "eval.txt",
        tmp_path / ".venv" / "package.py",
        tmp_path / ".git" / "config.txt",
    ]
    included.parent.mkdir(parents=True)
    included.write_text("atomic_marker = True", encoding="utf-8")
    for path in excluded:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("atomic_marker = True", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    result = execute_tool("search_code_files", {"keyword": "atomic_marker"})
    evidence = tool_result_to_evidence(result)

    assert [item["source"] for item in evidence] == ["src/active.py"]


def test_atomic_evidence_preserves_citation_validation_contract() -> None:
    evidence = tool_result_to_evidence(_result(
        "search_code_files", "命中内容：\nsrc/a.py:3: atomic_marker = True",
    ))
    evidence = normalize_and_deduplicate_evidence(evidence)
    evidence = filter_evidence(evidence, query="atomic marker")
    evidence = rank_evidence(evidence)

    validation = validate_answer_evidence(
        final_answer="已确认项目定义了标记。[E1]", evidence=evidence,
    )
    assert validation["valid"] is True
