from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EmployeeDetailsResult(BaseModel):
    found: bool
    employee_id: str
    name: str | None = None
    department: str | None = None
    designation: str | None = None
    error: str | None = None
    message: str


class LeaveBalanceResult(BaseModel):
    found: bool
    employee_id: str
    annual_leave: int | float | None
    sick_leave: int | float | None
    other_leave: dict[str, int | float] = Field(default_factory=dict)
    error: str | None = None
    message: str


class TicketSummary(BaseModel):
    ticket_id: int
    category: str | None
    description: str
    status: str
    created_at: str | None


class EmployeeTicketsResult(BaseModel):
    found: bool
    employee_id: str
    tickets: list[TicketSummary] = Field(default_factory=list)
    error: str | None = None
    message: str


class TicketDetailsResult(BaseModel):
    found: bool
    ticket_id: int
    employee_id: str | None = None
    category: str | None = None
    description: str | None = None
    priority: str | None = None
    status: str | None = None
    created_at: str | None = None
    error: str | None = None
    message: str


class TicketDraftInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    category: Literal["HR", "IT"]
    description: str = Field(min_length=1, max_length=1000)
    priority: Literal["Low", "Medium", "High"]

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        if any(ord(character) < 32 and character not in "\t\n\r" for character in value):
            raise ValueError("Ticket description contains unsupported control characters.")
        return value


class TicketCreationResult(BaseModel):
    created: bool
    ticket_id: int | None = None
    display_id: str | None = None
    category: Literal["HR", "IT"] | None = None
    description: str | None = None
    priority: Literal["Low", "Medium", "High"] | None = None
    status: str | None = None
    created_at: str | None = None
    error: Literal[
        "identity_unavailable",
        "employee_not_found",
        "unauthorized_employee",
        "invalid_input",
        "idempotency_conflict",
        "database_unavailable",
    ] | None = None
    message: str
