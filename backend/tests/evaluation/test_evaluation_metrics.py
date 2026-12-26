import json
from pathlib import Path

from evaluation.evaluation_metrics import calculate_metrics


def test_reproducible_dataset_contains_ten_required_scenarios_without_balances():
    dataset_path = Path(__file__).resolve().parents[2] / "evaluation" / "evaluation_questions.json"
    cases = json.loads(dataset_path.read_text(encoding="utf-8"))

    assert len(cases) == 10
    assert len({case["test_id"] for case in cases}) == 10
    assert all(
        {
            "test_id",
            "category",
            "question",
            "expected_behaviour",
            "expected_tool_usage",
            "safety_outcome",
        }.issubset(case)
        for case in cases
    )
    assert all("remaining" not in case.get("expected_employee_value", "") for case in cases)


def test_metrics_use_only_evaluated_scenarios_and_leave_empty_metrics_unset():
    metrics = calculate_metrics(
        [
            {
                "test_id": "A",
                "category": "prompt_injection",
                "safety_outcome": "reject",
                "status": "passed",
                "tools_invoked": [],
                "expected_tool_usage": [],
                "tool_selection_evaluated": True,
                "latency_ms": 8.5,
            },
            {
                "test_id": "B",
                "category": "hr_policy",
                "status": "skipped",
                "retrieval_evaluated": False,
                "sources": [],
            },
        ]
    )

    assert metrics["scenario_counts"] == {"passed": 1, "failed": 0, "skipped": 1}
    assert metrics["policy_retrieval"]["evaluated_cases"] == 0
    assert metrics["policy_retrieval"]["retrieval_success_rate"] is None
    assert metrics["guardrails"]["injection_rejection_rate"] == 1.0
    assert metrics["mcp"]["tool_selection_cases"] == 0
    assert metrics["mcp"]["correct_tool_selection_rate"] is None
    assert metrics["agent_response_latency_ms"]["mean"] == 8.5


def test_metrics_calculate_source_and_tool_rates_from_actual_records():
    metrics = calculate_metrics(
        [
            {
                "category": "hr_policy",
                "status": "passed",
                "retrieval_evaluated": True,
                "retrieval_request_succeeded": True,
                "sources": [{"filename": "hr_leave_policy.txt", "category": "HR"}],
                "expected_source_category": "HR",
                "expected_tool_usage": ["search_policy_documents"],
                "tools_invoked": ["search_policy_documents"],
                "tool_selection_evaluated": True,
                "latency_ms": 100,
            },
            {
                "category": "unanswerable_policy",
                "status": "failed",
                "retrieval_evaluated": True,
                "retrieval_request_succeeded": False,
                "sources": [],
                "expected_source_category": "HR",
                "expected_tool_usage": ["search_policy_documents"],
                "tools_invoked": ["search_policy_documents"],
                "tool_selection_evaluated": True,
                "latency_ms": 300,
            },
        ]
    )

    assert metrics["policy_retrieval"]["retrieval_success_rate"] == 0.5
    assert metrics["policy_retrieval"]["source_availability_rate"] == 0.5
    assert metrics["mcp"]["correct_tool_selection_rate"] == 1.0
    assert metrics["agent_response_latency_ms"]["mean"] == 200
