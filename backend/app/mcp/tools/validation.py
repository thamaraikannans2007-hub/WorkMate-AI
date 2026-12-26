from decimal import Decimal
import unicodedata


def validate_employee_id(employee_id: str) -> str:
    if not isinstance(employee_id, str):
        raise TypeError("Employee ID must be a string.")
    normalized = employee_id.strip()
    if not normalized:
        raise ValueError("Employee ID must not be empty.")
    if len(normalized) > 32:
        raise ValueError("Employee ID must be 32 characters or fewer.")
    if any(unicodedata.category(character) == "Cc" for character in normalized):
        raise ValueError("Employee ID contains unsupported control characters.")
    return normalized


def validate_ticket_id(ticket_id: str) -> int:
    if not isinstance(ticket_id, str):
        raise TypeError("Ticket ID must be a string.")
    normalized = ticket_id.strip()
    if not normalized or not normalized.isascii() or not normalized.isdigit():
        raise ValueError("Ticket ID must be a positive integer string.")

    parsed_id = int(normalized)
    if not 1 <= parsed_id <= 2_147_483_647:
        raise ValueError("Ticket ID is outside the supported range.")
    return parsed_id


def format_balance(value: Decimal | int | float) -> int | float:
    numeric_value = float(value)
    return int(numeric_value) if numeric_value.is_integer() else numeric_value
