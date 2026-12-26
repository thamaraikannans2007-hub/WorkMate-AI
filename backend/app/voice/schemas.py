from typing import Literal

from pydantic import BaseModel, Field

from app.agent.schemas import ChatSource
from app.mcp.schemas import TicketCreationResult, TicketDraftInput


class VoiceChatResponse(BaseModel):
    status: Literal["success", "rejected", "error"]
    transcript: str
    answer: str
    language: str | None = None
    audio_url: str | None = None
    tools_used: list[str] = Field(default_factory=list)
    sources: list[ChatSource] = Field(default_factory=list)
    conversation_id: str | None = None
    ticket_preview: TicketDraftInput | None = None
    ticket: TicketCreationResult | None = None
