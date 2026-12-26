from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import settings
from app.mcp.schemas import TicketCreationResult, TicketDraftInput
from app.mcp.tools.validation import validate_employee_id

CONVERSATION_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_-]{7,127}$"


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(
        min_length=1, max_length=settings.memory_max_message_length
    )
    employee_id: str | None = Field(default=None, min_length=1, max_length=32)
    conversation_id: str | None = Field(
        default=None, min_length=8, max_length=128, pattern=CONVERSATION_ID_PATTERN
    )

    @field_validator("message")
    @classmethod
    def trim_message(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Message must not be blank.")
        return normalized

    @field_validator("employee_id")
    @classmethod
    def normalize_employee_id(cls, value: str | None) -> str | None:
        return validate_employee_id(value) if value is not None else None


class ChatSource(BaseModel):
    filename: str
    category: Literal["HR", "IT"]
    page_number: int | None = None
    similarity_score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    excerpt: str = ""


class ChatResponse(BaseModel):
    answer: str
    sources: list[ChatSource] = Field(default_factory=list)
    tools_used: list[str] = Field(default_factory=list)
    status: Literal["success", "rejected", "error"]
    conversation_id: str | None = None
    ticket_preview: TicketDraftInput | None = None
    ticket: TicketCreationResult | None = None


class ConversationCreated(BaseModel):
    conversation_id: str


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ConversationHistory(BaseModel):
    conversation_id: str
    messages: list[ConversationMessage] = Field(default_factory=list)
