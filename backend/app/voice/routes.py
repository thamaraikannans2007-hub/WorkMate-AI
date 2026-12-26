import asyncio
import logging
import os
import re
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, Path as ApiPath, UploadFile
from fastapi.responses import FileResponse

from app.config import settings
from app.voice.audio_validation import AudioValidationError
from app.voice.schemas import VoiceChatResponse
from app.voice.stt import EmptyTranscriptionError, SpeechToTextError
from app.voice.tts import SpeechSynthesisError
from app.voice.voice_pipeline import process_voice_audio

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/voice", tags=["voice"])
_AUDIO_ID_PATTERN = r"^[0-9a-f]{32}$"
_AUDIO_FILENAME = re.compile(r"^[0-9a-f]{32}\.wav$")

# Local speech models are memory heavy on CPU-only machines, so at most
# VOICE_MAX_CONCURRENT_REQUESTS recordings are processed at once. Requests above
# that limit are rejected immediately instead of queueing and exhausting RAM.
_speech_slots = asyncio.Semaphore(settings.voice_max_concurrent_requests)


def _storage_root() -> Path:
    root = settings.voice_audio_storage_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def cleanup_expired_audio(*, now: float | None = None) -> int:
    root = settings.voice_audio_storage_dir.resolve()
    if not root.exists():
        return 0
    current_time = time.time() if now is None else now
    expiry_seconds = settings.voice_audio_expiry_minutes * 60
    removed = 0
    try:
        for path in root.iterdir():
            if not _AUDIO_FILENAME.fullmatch(path.name) or path.is_symlink():
                continue
            try:
                if current_time - path.stat().st_mtime >= expiry_seconds:
                    path.unlink()
                    removed += 1
            except FileNotFoundError:
                continue
    except OSError as exc:
        logger.warning("Voice audio cleanup failed (%s)", type(exc).__name__)
    return removed


def _save_audio(audio_bytes: bytes) -> str:
    root = _storage_root()
    audio_id = uuid4().hex
    destination = root / f"{audio_id}.wav"
    if destination.resolve().parent != root or destination.exists():
        raise OSError("Unable to create a unique audio file.")

    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", suffix=".tmp", dir=root, delete=False
        ) as temporary_file:
            temporary_name = temporary_file.name
            temporary_file.write(audio_bytes)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_name, destination)
    finally:
        if temporary_name and os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return audio_id


@router.post("/chat", response_model=VoiceChatResponse)
async def voice_chat(
    audio: UploadFile = File(...),
    conversation_id: str | None = Form(
        default=None,
        min_length=8,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{7,127}$",
    ),
) -> VoiceChatResponse:
    maximum_bytes = settings.voice_max_audio_size_mb * 1024 * 1024
    if _speech_slots.locked():
        raise HTTPException(
            status_code=503,
            detail="The voice service is busy. Please try again in a moment.",
        )
    try:
        audio_bytes = await audio.read(maximum_bytes + 1)
        if len(audio_bytes) > maximum_bytes:
            raise AudioValidationError("The audio recording is too large.", 413)
        async with _speech_slots:
            result = await process_voice_audio(
                audio_bytes,
                audio.content_type,
                conversation_id,
            )
        cleanup_expired_audio()
        audio_id = _save_audio(result.audio_bytes)
    except AudioValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
    except EmptyTranscriptionError:
        raise HTTPException(
            status_code=422,
            detail="No speech was recognized in the recording.",
        ) from None
    except SpeechToTextError:
        raise HTTPException(
            status_code=503,
            detail="Local speech recognition is unavailable for this recording.",
        ) from None
    except SpeechSynthesisError:
        raise HTTPException(
            status_code=503,
            detail="Local speech generation is unavailable right now.",
        ) from None
    except LookupError:
        raise HTTPException(status_code=404, detail="Conversation not found.") from None
    except Exception as exc:
        logger.error("Voice request failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=503,
            detail="The voice request could not be completed.",
        ) from None
    finally:
        await audio.close()

    return result.response.model_copy(
        update={"audio_url": f"/api/voice/audio/{audio_id}"}
    )


@router.get("/audio/{audio_id}")
def get_voice_audio(
    audio_id: str = ApiPath(pattern=_AUDIO_ID_PATTERN),
) -> FileResponse:
    cleanup_expired_audio()
    root = settings.voice_audio_storage_dir.resolve()
    audio_path = root / f"{audio_id}.wav"
    if audio_path.resolve().parent != root or audio_path.is_symlink():
        raise HTTPException(status_code=404, detail="Audio was not found.")
    if not audio_path.is_file():
        raise HTTPException(status_code=404, detail="Audio was not found.")
    return FileResponse(
        audio_path,
        media_type="audio/wav",
        filename="workmate-answer.wav",
    )
