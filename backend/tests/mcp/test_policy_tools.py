from unittest.mock import Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.mcp.tools import policy_tools


def test_policy_tool_reuses_existing_rag_search(patch_database_session, monkeypatch):
    session = Mock()
    patch_database_session(policy_tools, session)
    search = Mock(
        return_value={
            "question": "How do I request leave?",
            "results": [
                {
                    "filename": "hr_leave_policy.txt",
                    "category": "HR",
                    "page_number": None,
                    "chunk_text": "Request leave in the employee portal.",
                    "similarity_score": 0.88,
                }
            ],
            "message": "Relevant policy information retrieved.",
        }
    )
    monkeypatch.setattr(policy_tools, "search_policies", search)

    result = policy_tools.search_policy_documents(" How do I request leave? ")

    assert result.results[0].filename == "hr_leave_policy.txt"
    assert result.results[0].category == "HR"
    assert result.results[0].similarity_score == 0.88
    search.assert_called_once_with(session, "How do I request leave?")


def test_policy_tool_returns_empty_results_when_no_match(
    patch_database_session, monkeypatch
):
    patch_database_session(policy_tools, Mock())
    monkeypatch.setattr(
        policy_tools,
        "search_policies",
        lambda session, question: {
            "question": question,
            "results": [],
            "message": "No relevant policy information was found.",
        },
    )

    result = policy_tools.search_policy_documents("What is the company leave policy?")

    assert result.results == []
    assert result.message == "No relevant policy information was found."


@pytest.mark.parametrize("question", ["", "  "])
def test_policy_tool_rejects_empty_question(question):
    with pytest.raises(ValueError, match="valid HR or IT"):
        policy_tools.search_policy_documents(question)


def test_policy_tool_returns_safe_database_error(patch_database_session, monkeypatch):
    session = Mock()
    patch_database_session(policy_tools, session)
    monkeypatch.setattr(
        policy_tools,
        "search_policies",
        Mock(side_effect=SQLAlchemyError("private connection detail")),
    )

    result = policy_tools.search_policy_documents("How does the company leave policy work?")

    assert result.results == []
    assert "private connection detail" not in result.message
