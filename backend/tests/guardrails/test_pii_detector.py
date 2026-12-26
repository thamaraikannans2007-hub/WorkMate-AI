import pytest

from app.guardrails.pii_detector import (
    contains_sensitive_information,
    redact_sensitive_information,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Employee email is rahul@example.com.", "Employee email is [EMAIL REDACTED]."),
        ("Call +91 98765 43210.", "Call [PHONE REDACTED]."),
        ("Aadhaar: 1234 5678 9012", "Aadhaar: [AADHAAR REDACTED]"),
        ("PAN: ABCDE1234F", "PAN: [PAN REDACTED]"),
        ("Card: 4111 1111 1111 1111", "Card: [CARD NUMBER REDACTED]"),
    ],
)
def test_redacts_supported_pii(value, expected):
    assert redact_sensitive_information(value) == expected


def test_redacts_multiple_pii_values_in_one_response():
    text = "Email rahul@example.com, phone 98765 43210, PAN ABCDE1234F."

    result = redact_sensitive_information(text)

    assert "rahul@example.com" not in result
    assert "98765 43210" not in result
    assert "ABCDE1234F" not in result
    assert result.count("REDACTED") == 3


def test_normal_text_without_pii_is_unchanged():
    text = "Submit the leave request in the employee portal before your manager approves it."

    assert redact_sensitive_information(text) == text
    assert contains_sensitive_information(text) is False


def test_sensitive_detection_reports_supported_pii():
    assert contains_sensitive_information("Email rahul@example.com") is True


def test_redacts_quoted_passwords_and_prefixed_api_key_environment_variables():
    value = 'PASSWORD="two word secret" GROQ_API_KEY=gsk_abcdefghijklmnopqrstuvwxyz123456'

    result = redact_sensitive_information(value)

    assert "two word secret" not in result
    assert "gsk_abcdefghijklmnopqrstuvwxyz123456" not in result
    assert result.count("[SECRET REDACTED]") == 2
