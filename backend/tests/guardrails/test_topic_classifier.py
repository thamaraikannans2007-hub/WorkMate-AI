import pytest

from app.guardrails.topic_classifier import classify_topic


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("How do I request leave under the company policy?", "hr"),
        ("Can you check my employee leave balance?", "hr"),
        ("How can I reset my work password?", "it"),
        ("My laptop hardware needs support.", "it"),
        ("Show the support tickets for E102.", "it"),
        ("What is the company's official work-from-home policy?", "hr"),
        ("What is the company's IT security policy?", "it"),
        ("Tell me today's cricket score.", "unrelated"),
        ("Write a romantic poem.", "unrelated"),
        ("Explain cryptocurrency trading.", "unrelated"),
        ("What is the company's official international relocation policy?", "hr"),
        ("What are the attendance and working hours rules?", "hr"),
    ],
)
def test_classifies_hr_it_and_unrelated_questions(question, expected):
    assert classify_topic(question) == expected
