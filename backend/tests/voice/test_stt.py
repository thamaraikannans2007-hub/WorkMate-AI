from types import SimpleNamespace

import pytest

from app.voice import stt


@pytest.fixture(autouse=True)
def clear_model_cache():
    stt.reset_model_cache()
    yield
    stt.reset_model_cache()


def test_model_is_initialized_once_and_transcribes(monkeypatch):
    instances = []

    class FakeModel:
        def transcribe(self, audio):
            assert audio.read() == b"fake audio"
            return iter([SimpleNamespace(text="  What is leave policy? ")]), SimpleNamespace(language="en")

    def create_model():
        model = FakeModel()
        instances.append(model)
        return model

    monkeypatch.setattr(stt, "_create_model", create_model)

    first = stt.transcribe_audio(b"fake audio")
    second = stt.transcribe_audio(b"fake audio")

    assert first.text == "What is leave policy?"
    assert first.language == "en"
    assert second == first
    assert len(instances) == 1


def test_empty_audio_is_rejected_without_loading_model(monkeypatch):
    monkeypatch.setattr(stt, "_create_model", lambda: pytest.fail("model should not load"))

    with pytest.raises(stt.EmptyTranscriptionError):
        stt.transcribe_audio(b"")


def test_recording_without_speech_is_rejected(monkeypatch):
    monkeypatch.setattr(
        stt,
        "_create_model",
        lambda: SimpleNamespace(
            transcribe=lambda _: (iter([]), SimpleNamespace(language="en"))
        ),
    )

    with pytest.raises(stt.EmptyTranscriptionError):
        stt.transcribe_audio(b"nonempty audio")


def test_model_failure_does_not_log_audio_or_transcript(monkeypatch, caplog):
    monkeypatch.setattr(
        stt,
        "_create_model",
        lambda: SimpleNamespace(
            transcribe=lambda _: (_ for _ in ()).throw(RuntimeError("private speech"))
        ),
    )

    with pytest.raises(stt.SpeechToTextError):
        stt.transcribe_audio(b"private audio bytes")

    assert "private speech" not in caplog.text
    assert "private audio bytes" not in caplog.text


def test_model_loading_failure_is_wrapped(monkeypatch):
    monkeypatch.setattr(stt, "_create_model", lambda: (_ for _ in ()).throw(OSError()))

    with pytest.raises(stt.SpeechToTextError):
        stt.transcribe_audio(b"valid-ish audio")
