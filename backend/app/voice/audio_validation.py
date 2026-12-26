from dataclasses import dataclass


ALLOWED_AUDIO_TYPES = frozenset(
    {
        "audio/wav",
        "audio/x-wav",
        "audio/webm",
        "video/webm",
        "audio/ogg",
        "audio/mp4",
        "audio/mpeg",
    }
)


class AudioValidationError(ValueError):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedAudio:
    data: bytes
    content_type: str


def validate_audio_upload(
    data: bytes,
    content_type: str | None,
    *,
    max_size_bytes: int,
) -> ValidatedAudio:
    if not data:
        raise AudioValidationError("The audio recording is empty.", 422)
    if len(data) > max_size_bytes:
        raise AudioValidationError("The audio recording is too large.", 413)

    normalized_type = (content_type or "").split(";", maxsplit=1)[0].strip().lower()
    if normalized_type not in ALLOWED_AUDIO_TYPES:
        raise AudioValidationError("This audio format is not supported.", 415)
    if not _matches_signature(data, normalized_type):
        raise AudioValidationError("The uploaded file is not valid audio.", 415)

    return ValidatedAudio(data=data, content_type=normalized_type)


def _matches_signature(data: bytes, content_type: str) -> bool:
    if content_type in {"audio/wav", "audio/x-wav"}:
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    if content_type in {"audio/webm", "video/webm"}:
        return data.startswith(b"\x1aE\xdf\xa3")
    if content_type == "audio/ogg":
        return data.startswith(b"OggS")
    if content_type == "audio/mp4":
        return len(data) >= 12 and data[4:8] == b"ftyp"
    if content_type == "audio/mpeg":
        return data.startswith(b"ID3") or (
            len(data) >= 2 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0
        )
    return False
