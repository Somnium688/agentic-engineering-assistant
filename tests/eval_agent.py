import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from src.agent.service import build_initial_state, get_compiled_workflow
from src.evidence.validation import validate_answer_evidence
from src.observability.metrics import aggregate_run_metrics
from src.observability.trace import summarize
from src.core.version import APP_VERSION, EVALUATION_REPORT_SCHEMA_VERSION


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = PROJECT_ROOT / "tests" / "eval_cases.json"
CHALLENGE_CASES_PATH = PROJECT_ROOT / "tests" / "challenge_cases.json"
RESULTS_DIR = PROJECT_ROOT / "eval_results"
REPORT_SCHEMA_VERSION = EVALUATION_REPORT_SCHEMA_VERSION


def _safe_report_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _safe_report_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_safe_report_value(item) for item in value]
    if isinstance(value, str):
        return summarize(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return summarize(value)


def percentile(values: list[float], percent: float) -> float:
    """Return a deterministic linearly interpolated percentile using only Python."""
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    bounded = min(100.0, max(0.0, float(percent)))
    position = (len(ordered) - 1) * bounded / 100.0
    lower = int(position); upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * fraction, 3)


def _safe_run_metrics(result: dict[str, Any]) -> dict[str, Any]:
    metrics = result.get("run_metrics")
    if not isinstance(metrics, dict) or "event_count" not in metrics:
        metrics = aggregate_run_metrics(result.get("trace_events", []))
    if not isinstance(metrics, dict) or "event_count" not in metrics:
        metrics = {}
    keys = ("total_duration_ms", "node_count", "tool_call_count", "tool_failed_count",
            "llm_call_count", "llm_failed_count", "fallback_used", "retry_count")
    defaults = {"fallback_used": False}
    return {key: metrics.get(key, defaults.get(key, 0)) for key in keys}


def aggregate_evaluation_metrics(case_results: list[dict[str, Any]]) -> dict[str, Any]:
    durations = [float(item.get("run_metrics", {}).get("total_duration_ms", 0) or 0) for item in case_results]
    total_tools = sum(int(item.get("run_metrics", {}).get("tool_call_count", 0) or 0) for item in case_results)
    failed_tools = sum(int(item.get("run_metrics", {}).get("tool_failed_count", 0) or 0) for item in case_results)
    fallback_cases = [item.get("id", "") for item in case_results if item.get("run_metrics", {}).get("fallback_used")]
    failure_reasons: dict[str, int] = {}
    for item in case_results:
        for failure in item.get("failures", []):
            reason = summarize(failure.get("dimension", "unknown"), max_length=120)
            failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
    count = len(case_results)
    average = lambda values: round(sum(values) / len(values), 3) if values else 0.0
    slowest = sorted(case_results, key=lambda item: (-float(item.get("run_metrics", {}).get("total_duration_ms", 0) or 0), str(item.get("id", ""))))[:5]
    most_tools = sorted(case_results, key=lambda item: (-int(item.get("run_metrics", {}).get("tool_call_count", 0) or 0), str(item.get("id", ""))))[:5]
    return {
        "total_duration_ms": {"average": average(durations), "min": min(durations, default=0.0),
                              "max": max(durations, default=0.0), "p50": percentile(durations, 50),
                              "p95": percentile(durations, 95)},
        "average_node_count": average([item.get("run_metrics", {}).get("node_count", 0) for item in case_results]),
        "average_tool_call_count": average([item.get("run_metrics", {}).get("tool_call_count", 0) for item in case_results]),
        "tool_failure_rate": failed_tools / total_tools if total_tools else 0.0,
        "llm_fallback_rate": len(fallback_cases) / count if count else 0.0,
        "average_accepted_evidence_count": average([item.get("accepted_evidence_count", 0) for item in case_results]),
        "average_rejected_evidence_count": average([item.get("rejected_evidence_count", 0) for item in case_results]),
        "citation_validation_rate": sum(bool(item.get("citation_validation", {}).get("valid")) for item in case_results) / count if count else 0.0,
        "context_enough_rate": sum(bool(item.get("context_enough")) for item in case_results) / count if count else 0.0,
        "slowest_cases": [{"id": item.get("id", ""), "total_duration_ms": item.get("run_metrics", {}).get("total_duration_ms", 0)} for item in slowest],
        "most_tool_calls_cases": [{"id": item.get("id", ""), "tool_call_count": item.get("run_metrics", {}).get("tool_call_count", 0)} for item in most_tools],
        "fallback_cases": fallback_cases,
        "failure_reason_counts": failure_reasons,
    }


def contains_fragment(actual_items: list[str], expected_fragment: str) -> bool:
    expected_lower = expected_fragment.lower()
    return any(expected_lower in str(item).lower() for item in actual_items)


def check_fragments(actual_items: list[str], expected_items: list[str]) -> tuple[bool, list[str]]:
    missing = [item for item in expected_items if not contains_fragment(actual_items, item)]
    return not missing, missing


def keywords_present(text: str, keywords: list[str]) -> tuple[bool, list[str], float]:
    if not keywords:
        return True, [], 1.0

    text_lower = text.lower()
    missing = [keyword for keyword in keywords if keyword.lower() not in text_lower]
    hits = len(keywords) - len(missing)
    required_hits = max(1, len(keywords) // 2)
    return hits >= required_hits, missing, hits / len(keywords)


def evaluate_case(app: Any, case: dict[str, Any]) -> dict[str, Any]:
    result = app.invoke(build_initial_state(case["question"]))
    checks: dict[str, bool] = {}
    failures: list[dict[str, str]] = []
    citation_validation = validate_answer_evidence(
        final_answer=result.get("final_answer", ""), evidence=result.get("evidence", []),
        top_k=result.get("evidence_top_k"), explicit_file_entities=result.get("key_entities", []),
    )
    checks["citation_validation"] = citation_validation["valid"]
    if not citation_validation["valid"]:
        failures.append({"dimension": "citation validation", "message": repr(citation_validation["errors"])})

    checks["task_type"] = result.get("task_type") == case["expected_task_type"]
    if not checks["task_type"]:
        failures.append(
            {
                "dimension": "task_type mismatch",
                "message": f"expected {case['expected_task_type']!r}, got {result.get('task_type')!r}",
            }
        )

    checks["context_enough"] = result.get("context_enough") == case["expected_context_enough"]
    if not checks["context_enough"]:
        failures.append(
            {
                "dimension": "context_enough mismatch",
                "message": f"expected {case['expected_context_enough']!r}, got {result.get('context_enough')!r}",
            }
        )

    missing_ok, missing_entities_missing = check_fragments(
        result.get("missing_entities", []),
        case.get("expected_missing_entities", []),
    )
    checks["missing_entities"] = missing_ok
    for entity in missing_entities_missing:
        failures.append(
            {
                "dimension": "missing_entities missing",
                "message": f"expected entity {entity!r}, actual={result.get('missing_entities', [])!r}",
            }
        )

    expected_tools = case.get("expected_tools", [])
    tool_history = result.get("tool_history", [])
    checks["tool_history"] = not expected_tools or any(
        contains_fragment(tool_history, tool) for tool in expected_tools
    )
    if not checks["tool_history"]:
        failures.append(
            {
                "dimension": "expected tool not found",
                "message": f"expected one of {expected_tools!r}, actual={tool_history!r}",
            }
        )

    expected_vector_tools = case.get("expected_vector_tools", [])
    checks["vector_tool"] = not expected_vector_tools or any(
        contains_fragment(tool_history, tool) for tool in expected_vector_tools
    )
    if not checks["vector_tool"]:
        failures.append(
            {
                "dimension": "expected vector tool not found",
                "message": f"expected one of {expected_vector_tools!r}, actual={tool_history!r}",
            }
        )

    matched_ok, missing_files = check_fragments(
        result.get("matched_files", []),
        case.get("expected_matched_files", []),
    )
    checks["matched_files"] = matched_ok
    for file_fragment in missing_files:
        failures.append(
            {
                "dimension": "expected matched file not found",
                "message": f"expected file fragment {file_fragment!r}, actual={result.get('matched_files', [])!r}",
            }
        )

    answer_ok, missing_keywords, answer_keyword_ratio = keywords_present(
        result.get("final_answer", ""),
        case.get("expected_answer_keywords", []),
    )
    checks["answer_keywords"] = answer_ok
    if not answer_ok:
        failures.append(
            {
                "dimension": "answer keyword missing",
                "message": f"missing too many expected keywords: {missing_keywords!r}",
            }
        )

    passed = all(checks.values())
    run_metrics = _safe_run_metrics(result)
    evidence = result.get("evidence", [])
    accepted_evidence_count = sum(item.get("status") == "accepted" for item in evidence if isinstance(item, dict))
    rejected_evidence_count = sum(item.get("status") == "rejected" for item in evidence if isinstance(item, dict))
    return {
        "id": case["id"],
        "category": case.get("category", ""),
        "question": summarize(case["question"]),
        "passed": passed,
        "checks": checks,
        "failures": [{"dimension": summarize(item["dimension"], max_length=120),
                      "message": summarize(item["message"])} for item in failures],
        "answer_keyword_ratio": answer_keyword_ratio,
        "citation_validation": citation_validation,
        "context_enough": bool(result.get("context_enough")),
        "accepted_evidence_count": accepted_evidence_count,
        "rejected_evidence_count": rejected_evidence_count,
        "run_metrics": run_metrics,
        **run_metrics,
        "actual": {
            "task_type": result.get("task_type"),
            "context_enough": result.get("context_enough"),
            "missing_entities": result.get("missing_entities", []),
            "tool_history": result.get("tool_history", []),
            "matched_files": result.get("matched_files", []),
            "vector_matched_files": result.get("vector_matched_files", []),
            "retry_count": result.get("retry_count", 0),
        },
    }


def ratio(results: list[dict[str, Any]], check_name: str) -> float:
    if not results:
        return 0.0
    return sum(1 for result in results if result["checks"].get(check_name, True)) / len(results)


def build_report(case_results: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    case_results = _safe_report_value(case_results)
    total = len(case_results)
    passed = sum(1 for result in case_results if result["passed"])
    failed = total - passed

    metrics = {
        "task_type_accuracy": ratio(case_results, "task_type"),
        "context_enough_accuracy": ratio(case_results, "context_enough"),
        "missing_entities_accuracy": ratio(case_results, "missing_entities"),
        "tool_history_hit_rate": ratio(case_results, "tool_history"),
        "matched_files_hit_rate": ratio(case_results, "matched_files"),
        "answer_keyword_hit_rate": ratio(case_results, "answer_keywords"),
        "vector_tool_hit_rate": ratio(case_results, "vector_tool"),
        "citation_validation_rate": ratio(case_results, "citation_validation"),
        "overall_pass_rate": passed / total if total else 0.0,
    }
    evaluation_metrics = aggregate_evaluation_metrics(case_results)

    return {
        "schema_version": REPORT_SCHEMA_VERSION, "app_version": APP_VERSION,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": mode,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "total": total,
        "passed": passed,
        "failed": failed,
        "overall_pass_rate": metrics["overall_pass_rate"],
        "metrics": metrics,
        "evaluation_metrics": evaluation_metrics,
        "cases": case_results,
    }


def save_report(report: dict[str, Any]) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    mode = report.get("mode", "regression")
    latest_path = RESULTS_DIR / f"eval_report_{mode}_latest.json"
    timestamp_path = RESULTS_DIR / f"eval_report_{mode}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    report_text = json.dumps(report, ensure_ascii=False, indent=2)
    latest_path.write_text(report_text, encoding="utf-8")
    timestamp_path.write_text(report_text, encoding="utf-8")


def print_summary(report: dict[str, Any]) -> None:
    print(f"\n=== {report.get('mode', 'regression').upper()} Evaluation ===")
    for case_result in report["cases"]:
        if case_result["passed"]:
            print(f"PASS {case_result['id']}")
        else:
            print(f"FAIL {case_result['id']}")
            for failure in case_result["failures"]:
                print(f"  - {failure['dimension']}: {failure['message']}")

    print("\n=== Evaluation Summary ===")
    print(f"Total: {report['total']}")
    print(f"Passed: {report['passed']}")
    print(f"Failed: {report['failed']}")
    print(f"Pass rate: {report['overall_pass_rate'] * 100:.1f}%")

    print("\n=== Metrics ===")
    for name, value in report["metrics"].items():
        print(f"{name}: {value * 100:.1f}%")

    print("\nReports saved:")
    mode = report.get("mode", "regression")
    print(f"eval_results/eval_report_{mode}_latest.json")
    print(f"eval_results/eval_report_{mode}_<timestamp>.json")


def load_cases(mode: str) -> list[dict[str, Any]]:
    if mode == "regression":
        return json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if mode == "challenge":
        return json.loads(CHALLENGE_CASES_PATH.read_text(encoding="utf-8"))
    raise ValueError(f"Unsupported mode: {mode}")


def run_mode(app: Any, mode: str) -> dict[str, Any]:
    cases = load_cases(mode)
    case_results = []

    for case in cases:
        try:
            case_results.append(evaluate_case(app, case))
        except Exception as exc:
            case_results.append(
                {
                    "id": case["id"],
                    "category": case.get("category", ""),
                    "question": summarize(case["question"]),
                    "passed": False,
                    "checks": {
                        "citation_validation": False,
                        "task_type": False,
                        "context_enough": False,
                        "missing_entities": False,
                        "tool_history": False,
                        "matched_files": False,
                        "answer_keywords": False,
                        "vector_tool": False,
                    },
                    "failures": [{"dimension": "case exception", "message": summarize(exc)}],
                    "answer_keyword_ratio": 0.0,
                    "citation_validation": {"valid": False},
                    "context_enough": False,
                    "accepted_evidence_count": 0,
                    "rejected_evidence_count": 0,
                    "run_metrics": _safe_run_metrics({}),
                    **_safe_run_metrics({}),
                    "actual": {},
                }
            )

    report = build_report(case_results, mode)
    save_report(report)
    print_summary(report)
    return report


def save_all_report(reports: list[dict[str, Any]]) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    all_report = {
        "schema_version": REPORT_SCHEMA_VERSION, "app_version": APP_VERSION,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mode": "all",
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "reports": reports,
    }
    report_text = json.dumps(all_report, ensure_ascii=False, indent=2)
    (RESULTS_DIR / "eval_report_all_latest.json").write_text(report_text, encoding="utf-8")
    (RESULTS_DIR / f"eval_report_all_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json").write_text(
        report_text,
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the engineering assistant Agent.")
    parser.add_argument(
        "--mode",
        choices=["regression", "challenge", "all"],
        default="regression",
        help="Evaluation mode. Defaults to regression.",
    )
    args = parser.parse_args()

    app = get_compiled_workflow("v2")
    if args.mode == "all":
        reports = [run_mode(app, "regression"), run_mode(app, "challenge")]
        save_all_report(reports)
        print("\nALL mode finished. Regression and challenge pass rates are reported separately.")
        print("eval_results/eval_report_all_latest.json")
    else:
        run_mode(app, args.mode)


if __name__ == "__main__":
    main()
