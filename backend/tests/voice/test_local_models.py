import io
import os
import wave

import pytest

from app.voice.stt import _get_model
from app.voice.tts import synthesize_wav

pytestmark = pytest.mark.skipif(
    os.getenv("WORKMATE_RUN_LOCAL_VOICE_TESTS") != "1",
    reason="set WORKMATE_RUN_LOCAL_VOICE_TESTS=1 after local model setup",
)


def test_local_faster_whisper_model_initializes():
    assert callable(_get_model().transcribe)


def test_local_kokoro_generates_wav():
    output = synthesize_wav("WorkMate local voice check.")

    assert output.startswith(b"RIFF")
    with wave.open(io.BytesIO(output), "rb") as audio:
        assert audio.getframerate() == 24000
        assert audio.getnframes() > 0
