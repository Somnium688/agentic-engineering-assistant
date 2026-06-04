import json
from pathlib import Path

path = Path("eval_results/eval_report_latest.json")
data = json.loads(path.read_text(encoding="utf-8"))

cases = (
    data.get("case_results")
    or data.get("cases")
    or data.get("results")
    or data.get("details")
    or []
)

failed = []
for c in cases:
    if c.get("passed") is False or c.get("status") == "FAIL" or c.get("failures"):
        failed.append(c)

print(f"Failed cases: {len(failed)}")
print("=" * 80)

for c in failed:
    actual = c.get("actual", {}) or {}
    expected = c.get("expected", {}) or {}

    print("ID:", c.get("id") or c.get("case_id"))
    print("Question:", c.get("question"))
    print("Category:", c.get("category"))
    print("Failures:", c.get("failures"))

    print("Expected task_type:", expected.get("task_type") or c.get("expected_task_type"))
    print("Actual task_type:", actual.get("task_type"))

    print("Expected context_enough:", expected.get("context_enough") or c.get("expected_context_enough"))
    print("Actual context_enough:", actual.get("context_enough"))

    print("Expected tools:", expected.get("tools") or c.get("expected_tools"))
    print("Actual tool_history:", actual.get("tool_history"))

    print("Expected matched_files:", expected.get("matched_files") or c.get("expected_matched_files"))
    print("Actual matched_files:", actual.get("matched_files"))

    print("Expected missing_entities:", expected.get("missing_entities") or c.get("expected_missing_entities"))
    print("Actual missing_entities:", actual.get("missing_entities"))

    final_answer = actual.get("final_answer", "")
    print("Final answer preview:", final_answer[:300].replace("\n", " "))

    print("-" * 80)