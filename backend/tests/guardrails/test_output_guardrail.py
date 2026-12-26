from app.guardrails.output_guardrail import process_response


def test_process_response_redacts_nested_response_text():
    response = {
        "answer": "Contact rahul@example.com or call +91 98765 43210.",
        "sources": [{"chunk_text": "Employee PAN is ABCDE1234F."}],
        "score": 0.9,
    }

    safe_response = process_response(response)

    assert safe_response["answer"] == (
        "Contact [EMAIL REDACTED] or call [PHONE REDACTED]."
    )
    assert safe_response["sources"][0]["chunk_text"] == "Employee PAN is [PAN REDACTED]."
    assert safe_response["score"] == 0.9


def test_process_response_redacts_database_urls_and_credentials():
    response = "DATABASE_URL=postgresql://employee:pass@host/db API_KEY=sk-abcdef123456789012345678"

    safe_response = process_response(response)

    assert "postgresql://" not in safe_response
    assert "pass@host" not in safe_response
    assert "sk-abcdef" not in safe_response

