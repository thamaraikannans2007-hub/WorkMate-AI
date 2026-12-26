import io
import logging
import threading
from dataclasses import dataclass
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)


class SpeechToTextError(RuntimeError):
    """Raised when local speech recognition cannot process a recording."""


class EmptyTranscriptionError(SpeechToTextError):
    """Raised when a valid recording contains no recognizable speech."""


@dataclass(frozen=True)
class Transcription:
    text: str
    language: str | None


_model: Any | None = None
_model_lock = threading.Lock()
_inference_lock = threading.Lock()


def _create_model() -> Any:
    from faster_whisper import WhisperModel

    return WhisperModel(
        settings.voice_stt_model,
        device=settings.voice_stt_device,
        compute_type=settings.voice_stt_compute_type,
    )


def _get_model() -> Any:
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                try:
                    _model = _create_model()
                except Exception as exc:
                    logger.error("Local speech model initialization failed (%s)", type(exc).__name__)
                    raise SpeechToTextError(
                        "Local speech recognition is unavailable."
                    ) from None
    return _model


def transcribe_audio(audio_bytes: bytes) -> Transcription:
    if not audio_bytes:
        raise EmptyTranscriptionError("The audio recording is empty.")

    try:
        model = _get_model()
        with _inference_lock:
            segments, info = model.transcribe(io.BytesIO(audio_bytes))
            text = " ".join(segment.text.strip() for segment in segments).strip()
        language = getattr(info, "language", None)
    except SpeechToTextError:
        raise
    except Exception as exc:
        logger.warning("Local speech transcription failed (%s)", type(exc).__name__)
        raise SpeechToTextError("The audio could not be transcribed.") from None

    if not text:
        raise EmptyTranscriptionError("No speech was recognized in the recording.")
    return Transcription(text=text, language=language)


def reset_model_cache() -> None:
    """Clear the cached model; useful when changing model settings in-process."""
    global _model
    with _model_lock:
        _model = None
