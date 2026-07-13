import json

from tests.eval_agent import (
    _safe_run_metrics, aggregate_evaluation_metrics, build_report, percentile,
)


def _case(case_id: str, duration: float, tools: int = 0, tool_failed: int = 0,
          fallback: bool = False, accepted: int = 0, rejected: int = 0,
          context: bool = True, valid: bool = True, passed: bool = True) -> dict:
    run_metrics = {"total_duration_ms": duration, "node_count": 2, "tool_call_count": tools,
                   "tool_failed_count": tool_failed, "llm_call_count": 1, "llm_failed_count": int(fallback),
                   "fallback_used": fallback, "retry_count": 0}
    return {"id": case_id, "passed": passed, "checks": {"citation_validation": valid}, "failures": [],
            "run_metrics": run_metrics, **run_metrics, "accepted_evidence_count": accepted,
            "rejected_evidence_count": rejected, "citation_validation": {"valid": valid},
            "context_enough": context, "actual": {}}


def test_percentile_empty_single_and_interpolation() -> None:
    assert percentile([], 95) == 0
    assert percentile([7], 50) == 7
    assert percentile([0, 10], 50) == 5
    assert percentile([1, 2, 3, 4], 95) == 3.85


def test_empty_evaluation_set_and_report_compatibility() -> None:
    aggregate = aggregate_evaluation_metrics([])
    report = build_report([], "regression")
    assert aggregate["total_duration_ms"] == {"average": 0.0, "min": 0.0, "max": 0.0, "p50": 0.0, "p95": 0.0}
    assert report["total"] == report["passed"] == report["failed"] == 0
    assert "timestamp" in report and "metrics" in report and "cases" in report
    assert report["schema_version"] == "2.3" and report["generated_at"]


def test_single_and_multiple_case_aggregation() -> None:
    cases = [_case("one", 10, 2, accepted=2), _case("two", 30, 4, 2, True, 1, 3, False, False)]
    metrics = aggregate_evaluation_metrics(cases)
    assert metrics["total_duration_ms"]["average"] == 20
    assert metrics["average_node_count"] == 2
    assert metrics["average_tool_call_count"] == 3
    assert metrics["average_accepted_evidence_count"] == 1.5
    assert metrics["average_rejected_evidence_count"] == 1.5
    assert metrics["llm_fallback_rate"] == 0.5
    assert metrics["tool_failure_rate"] == 2 / 6
    assert metrics["citation_validation_rate"] == metrics["context_enough_rate"] == 0.5


def test_rankings_fallback_list_and_failure_categories() -> None:
    cases = [_case(str(index), duration, tools=index, fallback=index == 3) for index, duration in enumerate([2, 9, 5, 12, 1, 7])]
    cases[1]["failures"] = [{"dimension": "task_type mismatch", "message": "details"}]
    metrics = aggregate_evaluation_metrics(cases)
    assert [item["id"] for item in metrics["slowest_cases"]] == ["3", "1", "5", "2", "0"]
    assert [item["id"] for item in metrics["most_tool_calls_cases"]] == ["5", "4", "3", "2", "1"]
    assert metrics["fallback_cases"] == ["3"]
    assert metrics["failure_reason_counts"] == {"task_type mismatch": 1}


def test_legacy_result_without_metrics_uses_safe_defaults() -> None:
    metrics = _safe_run_metrics({"task_type": "legacy"})
    assert metrics["total_duration_ms"] == 0 and metrics["tool_call_count"] == 0
    assert metrics["fallback_used"] is False


def test_report_does_not_contain_sensitive_body() -> None:
    case = _case("secret", 1)
    case["question"] = "API_KEY=real-secret"
    case["failures"] = [{"dimension": "case exception", "message": "password=hunter2"}]
    case["evidence_content"] = "authorization: Bearer abc.def"
    serialized = json.dumps(build_report([case], "challenge"))
    assert "real-secret" not in serialized and "hunter2" not in serialized and "abc.def" not in serialized
    assert "[REDACTED]" in serialized
