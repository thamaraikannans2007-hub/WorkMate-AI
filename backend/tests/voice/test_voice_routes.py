import os
import time
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.voice import routes
from app.voice import voice_pipeline
from app.voice.audio_validation import AudioValidationError
from app.voice.schemas import VoiceChatResponse
from app.voice.stt import EmptyTranscriptionError, SpeechToTextError
from app.voice.tts import SpeechSynthesisError
from app.voice.voice_pipeline import VoicePipelineResult


WAV_BYTES = b"RIFFxxxxWAVEdata"
client = TestClient(app)


@pytest.fixture
def audio_storage(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "voice_audio_storage_dir", tmp_path)
    monkeypatch.setattr(settings, "voice_audio_expiry_minutes", 30)
    return tmp_path


def fake_result(conversation_id=None):
    return VoicePipelineResult(
        response=VoiceChatResponse(
            status="success",
            transcript="What is the leave policy?",
            answer="Check the leave policy.",
            language="en",
            tools_used=["search_policy_documents"],
            sources=[{"filename": "leave.txt", "category": "HR"}],
            conversation_id=conversation_id,
        ),
        audio_bytes=WAV_BYTES,
    )


def test_valid_audio_upload_and_audio_retrieval(monkeypatch, audio_storage):
    async def process(data, content_type, conversation_id):
        assert data == WAV_BYTES
        assert content_type == "audio/wav"
        assert conversation_id == "conversation_1"
        return fake_result(conversation_id)

    monkeypatch.setattr(routes, "process_voice_audio", process)
    response = client.post(
        "/api/voice/chat",
        files={"audio": ("..\\outside.wav", WAV_BYTES, "audio/wav")},
        data={"conversation_id": "conversation_1"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["transcript"] == "What is the leave policy?"
    assert body["sources"][0]["filename"] == "leave.txt"
    assert body["tools_used"] == ["search_policy_documents"]
    assert body["audio_url"].startswith("/api/voice/audio/")

    audio_response = client.get(body["audio_url"])
    assert audio_response.status_code == 200
    assert audio_response.headers["content-type"].startswith("audio/wav")
    assert audio_response.content == WAV_BYTES
    assert len(list(audio_storage.glob("*.wav"))) == 1


@pytest.mark.parametrize(
    ("content", "mime", "status_code"),
    [
        (b"", "audio/wav", 422),
        (b"not audio", "audio/wav", 415),
        (WAV_BYTES, "application/octet-stream", 415),
    ],
)
def test_invalid_audio_upload_is_rejected(monkeypatch, content, mime, status_code):
    monkeypatch.setattr(
        voice_pipeline.stt,
        "transcribe_audio",
        lambda *_: pytest.fail("STT must not run for invalid upload"),
    )

    response = client.post(
        "/api/voice/chat", files={"audio": ("question.wav", content, mime)}
    )

    assert response.status_code == status_code


def test_oversized_upload_is_rejected_before_pipeline(monkeypatch):
    monkeypatch.setattr(settings, "voice_max_audio_size_mb", 1)
    monkeypatch.setattr(
        routes,
        "process_voice_audio",
        lambda *args: pytest.fail("voice pipeline must not run for oversized audio"),
    )

    response = client.post(
        "/api/voice/chat",
        files={"audio": ("question.wav", b"x" * (1024 * 1024 + 1), "audio/wav")},
    )

    assert response.status_code == 413


def test_invalid_conversation_id_is_rejected(monkeypatch):
    monkeypatch.setattr(
        routes,
        "process_voice_audio",
        lambda *args: pytest.fail("invalid thread ID must not reach the agent"),
    )

    response = client.post(
        "/api/voice/chat",
        files={"audio": ("question.wav", WAV_BYTES, "audio/wav")},
        data={"conversation_id": "not valid!"},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("error", "status_code"),
    [
        (SpeechToTextError("private transcript"), 503),
        (EmptyTranscriptionError("private transcript"), 422),
        (SpeechSynthesisError("private answer"), 503),
        (RuntimeError("private transcript"), 503),
        (LookupError("private conversation"), 404),
    ],
)
def test_processing_failures_return_safe_errors(monkeypatch, error, status_code, caplog):
    async def fail(*args):
        raise error

    monkeypatch.setattr(routes, "process_voice_audio", fail)
    response = client.post(
        "/api/voice/chat", files={"audio": ("question.wav", WAV_BYTES, "audio/wav")}
    )

    assert response.status_code == status_code
    assert "private transcript" not in response.text
    assert "private answer" not in response.text
    assert "private transcript" not in caplog.text


def test_invalid_audio_identifier_cannot_traverse_directories(audio_storage):
    response = client.get("/api/voice/audio/..%2F..%2FREADME.md")

    assert response.status_code in {404, 422}
    assert not (audio_storage / "README.md").exists()


def test_expired_audio_is_removed(audio_storage):
    audio_id = uuid4().hex
    path = audio_storage / f"{audio_id}.wav"
    path.write_bytes(WAV_BYTES)
    old_time = time.time() - (31 * 60)
    os.utime(path, (old_time, old_time))

    response = client.get(f"/api/voice/audio/{audio_id}")

    assert response.status_code == 404
    assert not path.exists()


def test_temporary_file_is_removed_after_audio_save(audio_storage):
    audio_id = routes._save_audio(WAV_BYTES)

    assert (audio_storage / f"{audio_id}.wav").read_bytes() == WAV_BYTES
    assert not list(audio_storage.glob("*.tmp"))


def test_voice_demo_route_serves_local_page():
    response = client.get("/voice-demo")

    assert response.status_code == 200
    assert "MediaRecorder" in response.text
    assert "/api/voice/chat" in response.text


def test_busy_voice_service_returns_503_without_starting_work(monkeypatch):
    class SaturatedSlots:
        def locked(self) -> bool:
            return True

    monkeypatch.setattr(routes, "_speech_slots", SaturatedSlots())
    monkeypatch.setattr(
        routes,
        "process_voice_audio",
        lambda *args: pytest.fail("a saturated voice service must not start work"),
    )

    response = client.post(
        "/api/voice/chat", files={"audio": ("question.wav", WAV_BYTES, "audio/wav")}
    )

    assert response.status_code == 503
    assert "busy" in response.json()["detail"].lower()
