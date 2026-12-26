import pytest

from app.voice.audio_validation import AudioValidationError, validate_audio_upload


@pytest.mark.parametrize(
    ("content_type", "data"),
    [
        ("audio/wav", b"RIFF\x00\x00\x00\x00WAVEdata"),
        ("audio/webm;codecs=opus", b"\x1aE\xdf\xa3webm"),
        ("audio/ogg", b"OggS\x00ogg"),
        ("audio/mp4", b"\x00\x00\x00\x18ftypmp42"),
        ("audio/mpeg", b"ID3\x04\x00\x00"),
    ],
)
def test_supported_audio_types_are_accepted(content_type, data):
    result = validate_audio_upload(data, content_type, max_size_bytes=1024)

    assert result.data == data
    assert result.content_type == content_type.split(";", maxsplit=1)[0]


@pytest.mark.parametrize(
    ("data", "content_type", "max_size", "expected_status"),
    [
        (b"", "audio/wav", 1024, 422),
        (b"RIFFxxxxWAVEdata", "audio/wav", 4, 413),
        (b"not audio", "audio/wav", 1024, 415),
        (b"RIFFxxxxWAVEdata", "application/octet-stream", 1024, 415),
    ],
)
def test_invalid_uploads_are_rejected(data, content_type, max_size, expected_status):
    with pytest.raises(AudioValidationError) as error:
        validate_audio_upload(data, content_type, max_size_bytes=max_size)

    assert error.value.status_code == expected_status


def test_malicious_filename_is_not_part_of_validation():
    result = validate_audio_upload(
        b"RIFFxxxxWAVEdata", "audio/wav", max_size_bytes=1024
    )

    assert result.content_type == "audio/wav"
