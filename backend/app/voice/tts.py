import io
import logging
import re
import threading
import wave
from functools import lru_cache

from app.config import settings

logger = logging.getLogger(__name__)
_VOICE_PATTERN = re.compile(r"^[a-z]{2}_[a-z0-9_]+$")
_TTS_LOCK = threading.Lock()
_PIPELINE_LOAD_LOCK = threading.Lock()


class SpeechSynthesisError(RuntimeError):
    """Raised when local Kokoro speech generation fails."""


class VoiceConfigurationError(SpeechSynthesisError):
    """Raised when the configured Kokoro voice cannot be loaded."""


@lru_cache(maxsize=1)
def _load_pipeline(voice: str):
    if not _VOICE_PATTERN.fullmatch(voice):
        raise VoiceConfigurationError("The configured voice name is invalid.")

    try:
        return _create_pipeline(voice)
    except VoiceConfigurationError:
        raise
    except Exception as exc:
        logger.error("Local speech model initialization failed (%s)", type(exc).__name__)
        raise VoiceConfigurationError(
            "The configured local voice could not be loaded."
        ) from None


def _create_pipeline(voice: str):
    from kokoro import KPipeline

    pipeline = KPipeline(lang_code=voice[0], device="cpu")
    pipeline.load_voice(voice)
    return pipeline


def synthesize_wav(text: str) -> bytes:
    safe_text = text.strip() if isinstance(text, str) else ""
    if not safe_text:
        raise SpeechSynthesisError("There is no text to speak.")

    voice = settings.voice_tts_voice
    try:
        with _PIPELINE_LOAD_LOCK:
            pipeline = _load_pipeline(voice)
        with _TTS_LOCK:
            chunks = []
            for _, _, audio in pipeline(
                safe_text,
                voice=voice,
                speed=settings.voice_tts_speed,
            ):
                if audio is None:
                    continue
                if hasattr(audio, "detach"):
                    audio = audio.detach().cpu().numpy()
                chunks.append(audio)

        if not chunks:
            raise SpeechSynthesisError("The local voice produced no audio.")

        import numpy as np
        output = io.BytesIO()
        samples = np.nan_to_num(
            np.concatenate(chunks, axis=0).reshape(-1),
            nan=0.0,
            posinf=1.0,
            neginf=-1.0,
        )
        pcm_samples = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
        with wave.open(output, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(24000)
            wav_file.writeframes(pcm_samples.tobytes())
        return output.getvalue()
    except SpeechSynthesisError:
        raise
    except Exception as exc:
        logger.error("Local speech synthesis failed (%s)", type(exc).__name__)
        raise SpeechSynthesisError("The spoken answer could not be generated.") from None


def reset_pipeline_cache() -> None:
    """Clear the cached Kokoro pipeline; useful when changing voice settings."""
    _load_pipeline.cache_clear()
