import sys
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from app.voice import tts


@pytest.fixture(autouse=True)
def clear_pipeline_cache():
    tts.reset_pipeline_cache()
    yield
    tts.reset_pipeline_cache()


def test_pipeline_is_reused_and_returns_wav(monkeypatch):
    pipelines = []

    class FakePipeline:
        def __call__(self, text, *, voice, speed):
            assert text == "A safe answer."
            assert voice == "af_heart"
            assert speed == 1.0
            yield "A safe answer.", "safe", np.zeros(240, dtype=np.float32)

    def create_pipeline(voice):
        assert voice == "af_heart"
        pipeline = FakePipeline()
        pipelines.append(pipeline)
        return pipeline

    monkeypatch.setattr(tts, "_create_pipeline", create_pipeline)

    first = tts.synthesize_wav(" A safe answer. ")
    second = tts.synthesize_wav("A safe answer.")

    assert first.startswith(b"RIFF")
    assert second.startswith(b"RIFF")
    assert len(pipelines) == 1
    with wave.open(__import__("io").BytesIO(first), "rb") as output:
        assert output.getnchannels() == 1
        assert output.getframerate() == 24000
        assert output.getsampwidth() == 2


def test_empty_text_is_rejected(monkeypatch):
    monkeypatch.setattr(tts, "_create_pipeline", lambda _: pytest.fail("model should not load"))

    with pytest.raises(tts.SpeechSynthesisError):
        tts.synthesize_wav("   ")


def test_pipeline_initialization_checks_selected_voice(monkeypatch):
    loaded = []

    class FakePipeline:
        def __init__(self, *, lang_code, device):
            assert lang_code == "a"
            assert device == "cpu"

        def load_voice(self, voice):
            loaded.append(voice)

    monkeypatch.setitem(sys.modules, "kokoro", SimpleNamespace(KPipeline=FakePipeline))

    pipeline = tts._create_pipeline("af_heart")

    assert isinstance(pipeline, FakePipeline)
    assert loaded == ["af_heart"]


def test_invalid_voice_configuration_is_rejected(monkeypatch):
    monkeypatch.setattr(tts.settings, "voice_tts_voice", "../../outside")

    with pytest.raises(tts.VoiceConfigurationError):
        tts.synthesize_wav("Hello")


def test_voice_load_failure_is_reported(monkeypatch):
    def fail_to_load(_):
        raise ValueError("missing voice")

    monkeypatch.setattr(tts, "_create_pipeline", fail_to_load)

    with pytest.raises(tts.VoiceConfigurationError):
        tts.synthesize_wav("Hello")


def test_long_text_is_passed_to_kokoro_and_synthesized(monkeypatch):
    received = []

    class FakePipeline:
        def __call__(self, text, **kwargs):
            received.append(text)
            yield "part", "phonemes", SimpleNamespace(
                detach=lambda: SimpleNamespace(cpu=lambda: SimpleNamespace(numpy=lambda: np.zeros(120, dtype=np.float32)))
            )

    monkeypatch.setattr(tts, "_create_pipeline", lambda _: FakePipeline())
    long_text = "Workplace policy. " * 250

    result = tts.synthesize_wav(long_text)

    assert received == [long_text.strip()]
    assert result.startswith(b"RIFF")


def test_inference_failure_is_wrapped(monkeypatch):
    class FakePipeline:
        def __call__(self, *args, **kwargs):
            raise RuntimeError("private response text")
            yield

    monkeypatch.setattr(tts, "_create_pipeline", lambda _: FakePipeline())

    with pytest.raises(tts.SpeechSynthesisError):
        tts.synthesize_wav("Safe text")
