from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SearchRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)

    @field_validator("question")
    @classmethod
    def trim_question(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Question must not be blank.")
        return normalized


class SearchResult(BaseModel):
    filename: str
    category: Literal["HR", "IT"]
    page_number: int | None
    chunk_text: str
    similarity_score: float = Field(ge=-1.0, le=1.0)


class SearchResponse(BaseModel):
    question: str
    results: list[SearchResult]
    message: str


class IngestionResponse(BaseModel):
    status: Literal["success"]
    documents_processed: int
    documents_skipped: int
    chunks_created: int
