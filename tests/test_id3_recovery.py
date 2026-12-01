import pytest
from full_audio_revalidation import (
    original_warning_difference,
    positive_number,
    remove_id3_metadata,
)


def test_remove_id3v2_tag():
    id3v2_header = b"ID3" + bytes([3, 0, 0, 0, 0, 0, 10])
    id3v2_payload = b"\x00" * 10
    audio_payload = b"\xff\xfb\x90\x00" + b"\x11" * 50

    cleaned, removed = remove_id3_metadata(id3v2_header + id3v2_payload + audio_payload)

    assert cleaned == audio_payload
    assert removed == 20


def test_remove_id3v1_tag():
    audio_payload = b"\xff\xfb\x90\x00" + b"\x22" * 50
    id3v1_tag = b"TAG" + b"\x00" * 125

    cleaned, removed = remove_id3_metadata(audio_payload + id3v1_tag)

    assert cleaned == audio_payload
    assert removed == 128


def test_remove_combined_id3_tags():
    id3v2 = b"ID3" + bytes([3, 0, 0, 0, 0, 0, 10]) + (b"\x00" * 10)
    audio_payload = b"\xff\xfb\x90\x00" + b"\x33" * 50
    id3v1 = b"TAG" + b"\x00" * 125

    cleaned, removed = remove_id3_metadata(id3v2 + audio_payload + id3v1)

    assert cleaned == audio_payload
    assert removed == 148


def test_invalid_id3_version_raises():
    bad_header = b"ID3" + bytes([9, 0, 0, 0, 0, 0, 10]) + (b"\x00" * 30)
    with pytest.raises(ValueError, match="Unsupported ID3 version"):
        remove_id3_metadata(bad_header)


def test_positive_number():
    assert positive_number("12.5") == 12.5
    assert positive_number(0) is None
    assert positive_number(-3.2) is None
    assert positive_number("invalid") is None


def test_original_warning_difference():
    details = "Expected 1000 frames; decoded 980"
    assert original_warning_difference(details) == pytest.approx(2.0)
    assert original_warning_difference("No frame info") is None
