import io
import struct
import time
import wave

import pytest

from app.services import audio_files
from app.services.audio_files import AudioFileError, check_audio


def wav(seconds=3, rate=8000) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(b"\0\0" * int(rate * seconds))
    return out.getvalue()


def mp3(frames, kbps=128) -> bytes:
    """Silent stereo frames of 1152 samples at 44.1 kHz."""
    index = audio_files._KBPS_1.index(kbps)
    size = 144_000 * kbps // 44_100
    return (bytes([0xFF, 0xFB, index << 4, 0]) + b"\0" * (size - 4)) * frames


def flac(seconds=3, rate=44_100, channels=2) -> bytes:
    packed = rate << 44 | (channels - 1) << 41 | 15 << 36 | rate * seconds
    return b"fLaC\x80\0\0\x22" + b"\0" * 10 + packed.to_bytes(8) + b"\0" * 16


def box(name, *content) -> bytes:
    body = b"".join(content)
    return struct.pack(">I4s", len(body) + 8, name) + body


def m4a(brand=b"M4A ", kind=b"soun", seconds=3) -> bytes:
    entry = struct.pack(">I4s6xH8xHH4xHH", 36, b"mp4a", 1, 2, 16, 44_100, 0)
    trak = box(
        b"trak",
        box(
            b"mdia",
            box(b"mdhd", struct.pack(">IIIII", 0, 0, 0, 44_100, 44_100 * seconds)),
            box(b"hdlr", b"\0" * 8, kind, b"\0" * 12),
            box(b"minf", box(b"stbl", box(b"stsd", struct.pack(">II", 0, 1), entry))),
        ),
    )
    return box(b"ftyp", brand, b"\0" * 4) + box(b"moov", trak) + box(b"mdat", b"\0" * 64)


def id3(size=20) -> bytes:
    return b"ID3\x04\0\0" + bytes([0, 0, 0, size]) + b"\xff" * size


@pytest.mark.parametrize(
    ("data", "content_type", "ms", "rate", "channels"),
    [
        (wav(), "audio/wav", 3000, 8000, 1),
        (mp3(200), "audio/mpeg", 5224, 44_100, 2),
        (id3() + mp3(200), "audio/mpeg", 5224, 44_100, 2),
        (mp3(200) + b"TAG" + b"\0" * 125, "audio/mpeg", 5224, 44_100, 2),
        (flac(), "audio/flac", 3000, 44_100, 2),
        (id3() + flac(), "audio/flac", 3000, 44_100, 2),
        (m4a(), "audio/mp4", 3000, 44_100, 2),
        (m4a(brand=b"mp42"), "audio/mp4", 3000, 44_100, 2),
        (m4a(brand=b"isom"), "audio/mp4", 3000, 44_100, 2),
    ],
)
def test_each_format_is_recognised_and_measured(data, content_type, ms, rate, channels):
    checked = check_audio("name-does-not-matter.txt", data)
    assert (checked.content_type, checked.duration_ms) == (content_type, ms)
    assert (checked.sample_rate, checked.channels) == (rate, channels)


def test_a_changing_bitrate_does_not_distort_the_length():
    checked = check_audio("a.mp3", mp3(1000, 32) + mp3(3000, 320))
    assert checked.duration_ms == round(4000 * 1152 / 44_100 * 1000)


def test_an_info_frame_is_not_counted_as_music():
    info = bytearray(mp3(1))
    info[36:40] = b"Xing"
    assert check_audio("a.mp3", bytes(info) + mp3(200)).duration_ms == 5224


def test_a_placeholder_size_in_a_wav_is_ignored():
    data = bytearray(wav())
    data[40:44] = b"\xff\xff\xff\xff"
    assert check_audio("a.wav", bytes(data)).duration_ms == 3000


def test_a_malformed_text_field_does_not_matter():
    data = wav()
    text = b"LIST" + struct.pack("<I", 12) + b"INFOINAM\xff\xff\xff\xff"
    assert check_audio("a.wav", data[:36] + text + data[36:]).duration_ms == 3000


@pytest.mark.parametrize(
    ("data", "words"),
    [
        (b"", "empty"),
        (b"%PDF-1.7 not audio", "Only MP3"),
        (b"\xff", "Only MP3"),
        (wav()[:30], "damaged"),
        (wav()[:44], "damaged"),
        (mp3(1), "damaged"),
        (id3() + b"nothing", "damaged"),
        (flac()[:20], "damaged"),
        (m4a()[:-10], "damaged"),
        (box(b"ftyp", b"M4A "), "damaged"),
        (m4a(kind=b"vide"), "contains video"),
        (m4a(seconds=90_000), "24 hours"),
    ],
)
def test_other_files_are_refused(data, words):
    with pytest.raises(AudioFileError, match=words):
        check_audio("a", data)


def test_a_file_over_the_limit_is_refused(monkeypatch):
    monkeypatch.setattr(audio_files, "MAX_BYTES", 100)
    with pytest.raises(AudioFileError, match="larger than"):
        check_audio("a.wav", wav())


@pytest.mark.parametrize(
    "data",
    [
        b"\xff\xfb" + b"\xff" * 20_000_000,
        b"RIFF\0\0\0\0WAVE" + b"\0" * 20_000_000,
        box(b"ftyp", b"M4A ") + box(b"free") * 2_500_000,
    ],
    ids=["mp3", "wav", "m4a"],
)
def test_a_crafted_file_cannot_keep_the_server_busy(data):
    started = time.process_time()
    with pytest.raises(AudioFileError):
        check_audio("a", data)
    assert time.process_time() - started < 1
