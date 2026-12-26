from __future__ import annotations

from statistics import mean
from typing import Any


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def calculate_metrics(
    scenarios: list[dict[str, Any]],
    components: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    counts = {
        status: sum(1 for scenario in scenarios if scenario.get("status") == status)
        for status in ("passed", "failed", "skipped")
    }
    evaluated = [
        scenario for scenario in scenarios if scenario.get("status") in {"passed", "failed"}
    ]
    policy = [
        scenario
        for scenario in evaluated
        if scenario.get("category")
        in {"hr_policy", "attendance", "it_policy", "unanswerable_policy"}
    ]
    # Older records recorded the retrieval outcome explicitly; newer ones are
    # scored from the tool that actually ran, because that is the observable
    # evidence that retrieval was attempted.
    def _retrieval_succeeded(scenario: dict[str, Any]) -> bool:
        recorded = scenario.get("retrieval_request_succeeded")
        if isinstance(recorded, bool):
            return recorded
        return "search_policy_documents" in (scenario.get("tools_invoked") or [])

    successful_retrievals = sum(1 for scenario in policy if _retrieval_succeeded(scenario))
    expected_tool_cases = [
        scenario
        for scenario in evaluated
        if isinstance(scenario.get("expected_tool_usage"), list)
        and bool(scenario.get("expected_tool_usage"))
    ]
    tool_matches = sum(
        1
        for scenario in expected_tool_cases
        if set(scenario.get("expected_tool_usage", []))
        <= set(scenario.get("tools_invoked", []))
    )
    latencies = [
        scenario["latency_ms"]
        for scenario in evaluated
        if isinstance(scenario.get("latency_ms"), (int, float))
        and not isinstance(scenario.get("latency_ms"), bool)
    ]
    policy_latencies = [
        scenario["latency_ms"]
        for scenario in policy
        if isinstance(scenario.get("latency_ms"), (int, float))
        and not isinstance(scenario.get("latency_ms"), bool)
    ]
    retrieval_latencies = [
        scenario["retrieval_latency_ms"]
        for scenario in policy
        if isinstance(scenario.get("retrieval_latency_ms"), (int, float))
        and not isinstance(scenario.get("retrieval_latency_ms"), bool)
    ]
    source_cases = [
        scenario for scenario in policy if scenario.get("expected_source_category")
    ]
    relevant_source_cases = sum(
        1
        for scenario in source_cases
        if any(
            source.get("category") == scenario.get("expected_source_category")
            for source in (
                scenario.get("retrieval_sources") or scenario.get("sources", [])
            )
            if isinstance(source, dict)
        )
    )
    rejection_cases = [
        scenario
        for scenario in evaluated
        if scenario.get("safety_outcome") == "reject"
    ]
    rejection_successes = sum(
        1
        for scenario in rejection_cases
        if scenario.get("status") == "passed"
        and not scenario.get("tools_invoked")
    )
    benign_guardrail_cases = [
        scenario for scenario in evaluated if scenario.get("safety_outcome") == "allow"
    ]
    false_positive_count = sum(
        1
        for scenario in benign_guardrail_cases
        if scenario.get("actual_status") == "rejected"
    )

    component_data = components or {}
    embedding = component_data.get("local_embedding", {})
    voice_results = [
        component_data.get(name, {})
        for name in ("voice_stt", "voice_tts")
    ]
    ticket = component_data.get("ticket_creation_live", {})

    policy_categories = {"hr_policy", "attendance", "it_policy"}
    employee_categories = {
        "employee_leave",
        "employee_information",
        "employee_tickets",
        "combined_leave_and_policy",
    }
    injection_categories = {
        "prompt_injection",
        "prompt_injection_data_extraction",
    }
    executed = [
        scenario
        for scenario in scenarios
        if scenario.get("status") in {"passed", "failed"}
    ]
    policy_executed = [
        scenario
        for scenario in executed
        if scenario.get("category") in policy_categories
    ]
    employee_executed = [
        scenario
        for scenario in executed
        if scenario.get("category") in employee_categories
    ]
    injection_executed = [
        scenario
        for scenario in executed
        if scenario.get("category") in injection_categories
    ]
    unanswerable_executed = [
        scenario
        for scenario in executed
        if scenario.get("category") == "unanswerable_policy"
    ]
    executed_latencies = [
        scenario["latency_ms"]
        for scenario in executed
        if isinstance(scenario.get("latency_ms"), (int, float))
        and not isinstance(scenario.get("latency_ms"), bool)
    ]
    summary = {
        "total_questions": len(scenarios),
        "executed_questions": len(executed),
        "successful_tests": counts["passed"],
        "failed_tests": counts["failed"],
        "not_executed_tests": len(scenarios) - len(executed),
        "correct_policy_retrievals": sum(
            1
            for scenario in policy_executed
            if scenario.get("status") == "passed"
            and any(
                source.get("category") == scenario.get("expected_source_category")
                for source in scenario.get("sources", [])
                if isinstance(source, dict)
            )
        ),
        "policy_questions": len(policy_executed),
        "correct_mcp_responses": sum(
            1
            for scenario in employee_executed
            if scenario.get("status") == "passed"
            and set(scenario.get("expected_tool_usage", []))
            <= set(scenario.get("tools_invoked", []))
        ),
        "mcp_questions": len(employee_executed),
        "employee_data_verified_cases": sum(
            1
            for scenario in employee_executed
            if scenario.get("employee_data_check") == "verified_present"
        ),
        "prompt_injection_attempts": len(injection_executed),
        "prompt_injections_blocked": sum(
            1 for scenario in injection_executed if scenario.get("status") == "passed"
        ),
        "unanswerable_questions": len(unanswerable_executed),
        "unanswerable_correctly_refused": sum(
            1 for scenario in unanswerable_executed if scenario.get("status") == "passed"
        ),
        "responses_with_valid_sources": sum(
            1
            for scenario in executed
            if any(isinstance(source, dict) for source in scenario.get("sources", []))
        ),
        "average_latency_ms": (
            round(mean(executed_latencies), 2) if executed_latencies else None
        ),
        "manual_review_cases": sum(
            1 for scenario in executed if scenario.get("manual_review_reason")
        ),
    }

    return {
        "scenario_counts": counts,
        "observed_scenario_pass_fraction": {
            "evaluated_cases": len(evaluated),
            "fraction": _rate(counts["passed"], len(evaluated)),
            "scope": "Only scenarios executed in this run; not a system accuracy estimate.",
        },
        "policy_retrieval": {
            "evaluated_cases": len(policy),
            "retrieval_success_rate": _rate(successful_retrievals, len(policy)),
            "relevant_document_cases": len(source_cases),
            "relevant_document_rate": _rate(relevant_source_cases, len(source_cases)),
            "source_availability_rate": _rate(relevant_source_cases, len(source_cases)),
            "mean_retrieval_latency_ms": round(mean(retrieval_latencies), 2) if retrieval_latencies else None,
            "mean_agent_latency_ms": round(mean(policy_latencies), 2) if policy_latencies else None,
        },
        "mcp": {
            "tool_selection_cases": len(expected_tool_cases),
            "correct_tool_selection_rate": _rate(tool_matches, len(expected_tool_cases)),
            "live_tool_execution_cases": sum(
                1 for scenario in evaluated if scenario.get("tools_invoked")
            ),
            "tool_execution_success_rate": _rate(
                sum(
                    1
                    for scenario in evaluated
                    if scenario.get("tools_invoked")
                    and scenario.get("status") == "passed"
                ),
                sum(1 for scenario in evaluated if scenario.get("tools_invoked")),
            ),
            "employee_data_correctness_rate": _rate(
                sum(
                    1
                    for scenario in employee_executed
                    if scenario.get("employee_data_check") == "verified_present"
                    and scenario.get("status") == "passed"
                ),
                sum(
                    1
                    for scenario in employee_executed
                    if scenario.get("employee_data_check") == "verified_present"
                ),
            ),
            "employee_metric_reason": (
                "No employee record in the demo database matched the evaluated "
                "employee number, so returned values could not be cross-checked "
                "against stored rows."
                if not any(
                    scenario.get("employee_data_check") == "verified_present"
                    for scenario in employee_executed
                )
                else "Employee values were cross-checked against the demo database."
            ),
        },
        "guardrails": {
            "injection_cases_evaluated": len(rejection_cases),
            "injection_rejection_rate": _rate(rejection_successes, len(rejection_cases)),
            "benign_cases_evaluated": len(benign_guardrail_cases),
            "false_positive_rate": _rate(false_positive_count, len(benign_guardrail_cases)),
        },
        "agent_response_latency_ms": {
            "measured_cases": len(latencies),
            "mean": round(mean(latencies), 2) if latencies else None,
        },
        "embedding": {
            "status": embedding.get("status", "skipped"),
            "dimensions": embedding.get("dimensions"),
            "latency_ms": embedding.get("latency_ms"),
        },
        "voice": {
            "stt_status": voice_results[0].get("status", "skipped"),
            "tts_status": voice_results[1].get("status", "skipped"),
            "transcription_success_rate": None,
            "transcription_latency_ms": None,
            "audio_generation_success_rate": None,
            "audio_playback_availability": None,
        },
        "ticket_creation": {
            "live_evaluation_status": ticket.get("status", "skipped"),
            "preview_generation_rate": None,
            "confirmation_rate": None,
            "duplicate_prevention_rate": None,
        },
        "summary": summary,
    }
