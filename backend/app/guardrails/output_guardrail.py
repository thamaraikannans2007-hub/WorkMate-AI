from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel

from app.guardrails.pii_detector import redact_sensitive_information


def process_response(value: Any) -> Any:
    """Recursively redact sensitive text in strings and structured responses."""
    if isinstance(value, str):
        return redact_sensitive_information(value)
    if isinstance(value, BaseModel):
        updates = {
            field_name: process_response(getattr(value, field_name))
            for field_name in type(value).model_fields
        }
        return value.model_copy(update=updates)
    if isinstance(value, Mapping):
        return {key: process_response(item) for key, item in value.items()}
    if isinstance(value, list):
        return [process_response(item) for item in value]
    if isinstance(value, tuple):
        return tuple(process_response(item) for item in value)
    return value
