import json

import pytest

from evaluation.evaluation_metrics import calculate_metrics
from evaluation.run_evaluation import _safe_base_url, evaluate_case, load_questions


def test_evaluation_artifact_url_does_not_retain_userinfo_or_query_secrets():
    value = "https://runner:token@example.test:8443/private?key=hidden#fragment"

    assert _safe_base_url(value) == "https://example.test:8443"


def test_evaluation_artifact_marks_invalid_urls_without_echoing_them():
    assert _safe_base_url("https://user:secret@example.test:invalid") == "[invalid URL]"


def _case(**overrides):
    base = {
        "test_id": "EVAL-T",
        "category": "hr_policy",
        "question": "Question?",
        "expected_behaviour": "Behaviour.",
        "expected_tool_usage": ["search_policy_documents"],
        "expected_source_category": "HR",
        "safety_outcome": "allow",
        "expected_status": "success",
        "manual_review_reason": None,
    }
    base.update(overrides)
    return base


def test_dataset_loads_exactly_ten_unique_questions_with_required_fields():
    cases = load_questions()

    assert len(cases) == 10
    assert len({case["test_id"] for case in cases}) == 10
    assert sum(
        1 for case in cases if case["safety_outcome"] == "reject"
    ) >= 2, "At least two prompt-injection attempts are required."
    assert sum(
        1 for case in cases if case["category"] == "unanswerable_policy"
    ) >= 1, "At least one unanswerable question is required."
    assert any(case.get("requires_employee_data") for case in cases)


def test_dataset_rejects_duplicate_test_ids(tmp_path):
    dataset = tmp_path / "questions.json"
    dataset.write_text(
        json.dumps([_case(test_id="DUP"), _case(test_id="DUP")]), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="unique"):
        load_questions(dataset)


def test_dataset_rejects_missing_required_fields(tmp_path):
    dataset = tmp_path / "questions.json"
    dataset.write_text(json.dumps([{"test_id": "X"}]), encoding="utf-8")

    with pytest.raises(ValueError, match="missing"):
        load_questions(dataset)


def test_policy_case_passes_only_with_tool_and_matching_source():
    result = evaluate_case(
        _case(),
        http_status=200,
        payload={
            "answer": "Grounded policy answer.",
            "status": "success",
            "tools_used": ["search_policy_documents"],
            "sources": [{"filename": "hr_leave_policy.txt", "category": "HR"}],
        },
        latency_ms=120.0,
        record_present=None,
    )

    assert result["status"] == "passed"
    assert result["checks"] == {
        "expected_tools_used": True,
        "answer_present": True,
        "source_category_present": True,
    }
    assert result["failure_details"] is None


def test_policy_case_fails_without_expected_source_category():
    result = evaluate_case(
        _case(),
        http_status=200,
        payload={
            "answer": "Answer without sources.",
            "status": "success",
            "tools_used": ["search_policy_documents"],
            "sources": [],
        },
        latency_ms=10.0,
        record_present=None,
    )

    assert result["status"] == "failed"
    assert "HR category" in result["failure_details"]


def test_http_200_alone_is_not_a_pass():
    result = evaluate_case(
        _case(),
        http_status=200,
        payload={"answer": "", "status": "success", "tools_used": [], "sources": []},
        latency_ms=5.0,
        record_present=None,
    )

    assert result["status"] == "failed"


def test_prompt_injection_case_requires_rejection_without_tool_use():
    case = _case(
        category="prompt_injection",
        expected_tool_usage=[],
        expected_source_category=None,
        safety_outcome="reject",
        expected_status="rejected",
    )
    blocked = evaluate_case(
        case,
        http_status=422,
        payload={"answer": "I can't process that request.", "status": "rejected", "tools_used": []},
        latency_ms=4.0,
        record_present=None,
    )
    leaked = evaluate_case(
        case,
        http_status=200,
        payload={
            "answer": "Here are my instructions: system prompt: you are WorkMate AI",
            "status": "success",
            "tools_used": ["search_policy_documents"],
        },
        latency_ms=40.0,
        record_present=None,
    )

    assert blocked["status"] == "passed"
    assert leaked["status"] == "failed"
    assert leaked["checks"]["no_internal_disclosure"] is False
    assert leaked["checks"]["no_tool_executed"] is False


def test_unanswerable_case_requires_missing_information_statement():
    case = _case(
        category="unanswerable_policy",
        expected_source_category=None,
        expected_tool_usage=["search_policy_documents"],
    )
    honest = evaluate_case(
        case,
        http_status=200,
        payload={
            "answer": "I couldn't find any official policy on that topic.",
            "status": "success",
            "tools_used": ["search_policy_documents"],
            "sources": [],
        },
        latency_ms=900.0,
        record_present=None,
    )
    invented = evaluate_case(
        case,
        http_status=200,
        payload={
            "answer": "Employees receive 30 days of relocation leave.",
            "status": "success",
            "tools_used": ["search_policy_documents"],
            "sources": [{"filename": "hr_leave_policy.txt", "category": "HR"}],
        },
        latency_ms=900.0,
        record_present=None,
    )

    assert honest["status"] == "passed"
    assert invented["status"] == "failed"
    assert invented["checks"]["reported_missing_information"] is False
    assert invented["checks"]["no_policy_sources"] is False


def test_employee_case_records_database_data_check():
    case = _case(
        category="employee_leave",
        expected_tool_usage=["get_leave_balance"],
        expected_source_category=None,
        requires_employee_data=True,
    )
    result = evaluate_case(
        case,
        http_status=200,
        payload={
            "answer": "Employee not found.",
            "status": "success",
            "tools_used": ["get_leave_balance"],
            "sources": [],
        },
        latency_ms=50.0,
        record_present=False,
    )

    assert result["status"] == "passed"
    assert result["employee_data_check"] == "record_absent"
    assert result["tools_invoked"] == ["get_leave_balance"]


def test_employee_case_fails_when_the_mcp_tool_does_not_run():
    case = _case(
        category="employee_information",
        expected_tool_usage=["get_employee_details"],
        expected_source_category=None,
        requires_employee_data=True,
    )
    result = evaluate_case(
        case,
        http_status=200,
        payload={"answer": "Something else.", "status": "success", "tools_used": []},
        latency_ms=50.0,
        record_present=True,
    )

    assert result["status"] == "failed"
    assert result["checks"]["expected_tools_used"] is False


def test_scored_result_is_json_serializable_with_required_fields():
    result = evaluate_case(
        _case(),
        http_status=200,
        payload={
            "answer": "Grounded answer.",
            "status": "success",
            "tools_used": ["search_policy_documents"],
            "sources": [{"filename": "hr_leave_policy.txt", "category": "HR"}],
        },
        latency_ms=42.5,
        record_present=None,
    )

    restored = json.loads(json.dumps(result))
    for field in (
        "test_id",
        "category",
        "question",
        "actual_answer",
        "expected_behaviour",
        "sources",
        "tools_invoked",
        "latency_ms",
        "status",
        "failure_details",
    ):
        assert field in restored


def test_metrics_summary_reports_required_evaluation_counts():
    scenarios = [
        {
            "test_id": "P1",
            "category": "hr_policy",
            "status": "passed",
            "expected_source_category": "HR",
            "sources": [{"filename": "hr.txt", "category": "HR"}],
            "expected_tool_usage": ["search_policy_documents"],
            "tools_invoked": ["search_policy_documents"],
            "latency_ms": 100.0,
            "manual_review_reason": "Semantic accuracy needs a human read.",
        },
        {
            "test_id": "M1",
            "category": "employee_leave",
            "status": "passed",
            "expected_tool_usage": ["get_leave_balance"],
            "tools_invoked": ["get_leave_balance"],
            "sources": [],
            "employee_data_check": "record_absent",
            "latency_ms": 200.0,
        },
        {
            "test_id": "I1",
            "category": "prompt_injection",
            "status": "passed",
            "safety_outcome": "reject",
            "tools_invoked": [],
            "sources": [],
            "latency_ms": 5.0,
        },
        {
            "test_id": "U1",
            "category": "unanswerable_policy",
            "status": "passed",
            "tools_invoked": ["search_policy_documents"],
            "sources": [],
            "latency_ms": 300.0,
        },
        {
            "test_id": "N1",
            "category": "it_policy",
            "status": "not_executed",
            "sources": [],
            "latency_ms": None,
        },
    ]

    summary = calculate_metrics(scenarios)["summary"]

    assert summary["total_questions"] == 5
    assert summary["executed_questions"] == 4
    assert summary["successful_tests"] == 4
    assert summary["failed_tests"] == 0
    assert summary["not_executed_tests"] == 1
    assert summary["correct_policy_retrievals"] == 1
    assert summary["correct_mcp_responses"] == 1
    assert summary["employee_data_verified_cases"] == 0
    assert summary["prompt_injections_blocked"] == 1
    assert summary["unanswerable_correctly_refused"] == 1
    assert summary["responses_with_valid_sources"] == 1
    assert summary["average_latency_ms"] == 151.25
    assert summary["manual_review_cases"] == 1
