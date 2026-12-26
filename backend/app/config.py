from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WORKMATE_",
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "WorkMate AI"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    frontend_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        validation_alias="FRONTEND_ORIGINS",
    )
    database_url: SecretStr | None = Field(
        default=None, validation_alias="DATABASE_URL"
    )
    policy_documents_dir: Path = Field(
        default=Path(__file__).resolve().parents[1] / "data" / "policies",
        validation_alias="POLICY_DOCUMENTS_DIR",
    )
    embedding_model_name: str = Field(
        default=DEFAULT_EMBEDDING_MODEL_NAME,
        validation_alias="EMBEDDING_MODEL_NAME",
    )
    rag_top_k: int = Field(default=3, ge=1, le=20, validation_alias="RAG_TOP_K")
    rag_similarity_threshold: float = Field(
        default=0.35,
        ge=-1.0,
        le=1.0,
        validation_alias="RAG_SIMILARITY_THRESHOLD",
    )
    groq_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="GROQ_API_KEY",
    )
    groq_model: str | None = Field(
        default=None,
        validation_alias="GROQ_MODEL",
    )
    groq_temperature: float = Field(
        default=0.1,
        ge=0.0,
        le=2.0,
        validation_alias="GROQ_TEMPERATURE",
    )
    groq_max_tokens: int = Field(
        default=1024,
        ge=1,
        le=32768,
        validation_alias="GROQ_MAX_TOKENS",
    )
    groq_timeout_seconds: float = Field(
        default=30.0,
        ge=1.0,
        le=300.0,
        validation_alias="GROQ_TIMEOUT_SECONDS",
    )
    memory_max_messages: int = Field(
        default=20,
        ge=2,
        le=100,
        validation_alias="MEMORY_MAX_MESSAGES",
    )
    memory_max_message_length: int = Field(
        default=2000,
        ge=1,
        le=2000,
        validation_alias="MEMORY_MAX_MESSAGE_LENGTH",
    )
    demo_employee_id: str | None = Field(
        default=None, max_length=32, validation_alias="DEMO_EMPLOYEE_ID"
    )
    ticket_confirmation_expiry_minutes: int = Field(
        default=30,
        ge=1,
        le=1440,
        validation_alias="TICKET_CONFIRMATION_EXPIRY_MINUTES",
    )
    voice_stt_model: Literal["tiny", "base", "small"] = Field(
        default="small", validation_alias="VOICE_STT_MODEL"
    )
    voice_stt_device: Literal["cpu", "cuda", "auto"] = Field(
        default="cpu", validation_alias="VOICE_STT_DEVICE"
    )
    voice_stt_compute_type: Literal[
        "int8", "int8_float16", "float16", "float32"
    ] = Field(default="int8", validation_alias="VOICE_STT_COMPUTE_TYPE")
    voice_tts_provider: Literal["kokoro"] = Field(
        default="kokoro", validation_alias="VOICE_TTS_PROVIDER"
    )
    voice_tts_voice: str = Field(default="af_heart", validation_alias="VOICE_TTS_VOICE")
    voice_tts_speed: float = Field(
        default=1.0,
        ge=0.5,
        le=2.0,
        validation_alias="VOICE_TTS_SPEED",
    )
    voice_max_audio_size_mb: int = Field(
        default=20,
        ge=1,
        le=100,
        validation_alias="VOICE_MAX_AUDIO_SIZE_MB",
    )
    voice_max_concurrent_requests: int = Field(
        default=1,
        ge=1,
        le=8,
        validation_alias="VOICE_MAX_CONCURRENT_REQUESTS",
    )
    voice_audio_storage_dir: Path = Field(
        default=Path(__file__).resolve().parents[1] / "media" / "voice",
        validation_alias="VOICE_AUDIO_STORAGE_DIR",
    )
    voice_audio_expiry_minutes: int = Field(
        default=30,
        ge=1,
        le=1440,
        validation_alias="VOICE_AUDIO_EXPIRY_MINUTES",
    )

    @field_validator("policy_documents_dir")
    @classmethod
    def resolve_policy_documents_dir(cls, value: Path) -> Path:
        if value.is_absolute():
            return value
        return Path(__file__).resolve().parents[1] / value

    @field_validator("voice_audio_storage_dir")
    @classmethod
    def resolve_voice_audio_storage_dir(cls, value: Path) -> Path:
        if value.is_absolute():
            return value
        return Path(__file__).resolve().parents[1] / value

    @field_validator("demo_employee_id")
    @classmethod
    def normalize_demo_employee_id(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized = value.strip()
        if any(ord(character) < 32 for character in normalized):
            raise ValueError("DEMO_EMPLOYEE_ID contains unsupported characters.")
        return normalized


settings = Settings()
