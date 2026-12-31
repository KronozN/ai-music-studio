"""Checks an uploaded audio file and measures it, using only its content, never its name.

Uploads are untrusted, so every loop here is bounded. MP3 frames are all counted, because many
files do not state their length and guessing it from the first frames can be badly wrong.
"""

import hashlib
import struct
from collections.abc import Iterator
from dataclasses import dataclass

from ams_core.evidence_files import clean_file_name

MAX_BYTES = 50 * 1024 * 1024
MAX_SECONDS = 86_400
_MAX_PARTS = 10_000  # chunks or boxes in one file
_MAX_JUNK = 64 * 1024  # bytes that belong to no MP3 frame

EXTENSIONS = {
    "audio/mpeg": ".mp3",
    "audio/wav": ".wav",
    "audio/flac": ".flac",
    "audio/mp4": ".m4a",
}


class AudioFileError(ValueError):
    """The file cannot be accepted. The message is safe to show to the user."""


class _Unreadable(Exception):
    pass


@dataclass(frozen=True)
class CheckedAudio:
    file_name: str
    content_type: str
    size_bytes: int
    sha256: str
    duration_ms: int
    sample_rate: int
    channels: int


# Each reader returns seconds, sample rate and channels.
Measures = tuple[float, int, int]


def _wav(data: bytes) -> Measures:
    rate = channels = bytes_per_second = 0
    pos = 12
    for _ in range(_MAX_PARTS):
        name, size = struct.unpack_from("<4sI", data, pos)
        pos += 8
        if name == b"fmt ":
            channels, rate, bytes_per_second = struct.unpack_from("<HII", data, pos + 2)
        elif name == b"data":
            # Some tools write a placeholder size, so count only the bytes that are here.
            return min(size, len(data) - pos) / bytes_per_second, rate, channels
        pos += size + size % 2
    raise _Unreadable


def _flac(data: bytes, start: int) -> Measures:
    packed = int.from_bytes(data[start + 18 : start + 26])
    rate, samples = packed >> 44, packed & 0xFFFFFFFFF
    return samples / rate, rate, (packed >> 41 & 7) + 1


_KBPS_1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
_KBPS_2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
_MP3_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _mp3_frame(data: bytes, pos: int) -> tuple[int, int, int, int] | None:
    """The frame's bytes, samples, sample rate and channels, or None if none starts here."""
    if pos + 4 > len(data) or data[pos] != 0xFF or data[pos + 1] & 0xE6 != 0xE2:
        return None
    version, third = data[pos + 1] >> 3 & 3, data[pos + 2]
    kbps_index, rate_index = third >> 4, third >> 2 & 3
    if version not in _MP3_RATES or kbps_index in (0, 15) or rate_index == 3:
        return None
    rate = _MP3_RATES[version][rate_index]
    kbps, samples = (_KBPS_1, 1152) if version == 3 else (_KBPS_2, 576)
    size = samples // 8 * kbps[kbps_index] * 1000 // rate + (third >> 1 & 1)
    return size, samples, rate, 1 if data[pos + 3] >> 6 == 3 else 2


def _mp3(data: bytes, start: int) -> Measures:
    pos, junk, seconds = start, 0, 0.0
    first: tuple[int, int] | None = None
    while pos < len(data) and junk <= _MAX_JUNK:
        frame = _mp3_frame(data, pos)
        end = pos + frame[0] if frame else 0
        # Random bytes can look like a frame, so the first one must be followed by another.
        if frame and end <= len(data) and (first or _mp3_frame(data, end)):
            _, samples, rate, channels = frame
            head = data[pos : pos + 48]
            info_only = not first and any(m in head for m in (b"Xing", b"Info", b"VBRI"))
            first = first or (rate, channels)
            seconds += 0 if info_only else samples / rate
            pos = end
        else:
            following = data.find(b"\xff", pos + 1)
            if following < 0:
                break
            junk += following - pos
            pos = following
    if first is None:
        raise _Unreadable
    return seconds, *first


def _boxes(data: bytes, start: int, end: int) -> Iterator[tuple[bytes, int, int]]:
    """The MP4 boxes between two positions: name, and where the content starts and ends."""
    pos = start
    for _ in range(_MAX_PARTS):
        if pos + 8 > end:
            return
        size, name = struct.unpack_from(">I4s", data, pos)
        body = pos + 8
        if size == 1:
            (size,) = struct.unpack_from(">Q", data, body)
            body += 8
        stop = end if size == 0 else pos + size
        if stop < body or stop > end:
            raise _Unreadable  # damaged, or cut short
        yield name, body, stop
        pos = stop
    raise _Unreadable


def _box(data: bytes, start: int, end: int, *path: bytes) -> tuple[int, int]:
    for wanted in path:
        for name, body, stop in _boxes(data, start, end):
            if name == wanted:
                start, end = body, stop
                break
        else:
            raise _Unreadable
    return start, end


def _mp4(data: bytes) -> Measures:
    found: Measures | None = None
    start, end = _box(data, 0, len(data), b"moov")
    # Read the outer level to its end, so that a file that was cut short is noticed.
    for _ in _boxes(data, 0, len(data)):
        pass
    for name, body, stop in _boxes(data, start, end):
        if name != b"trak":
            continue
        media = _box(data, body, stop, b"mdia")
        handler = _box(data, *media, b"hdlr")[0]
        kind = data[handler + 8 : handler + 12]
        if kind == b"vide":
            raise AudioFileError("This file contains video. Upload only the audio.")
        if kind != b"soun" or found:
            continue
        times = _box(data, *media, b"mdhd")[0]
        layout, offset = (">IQ", 20) if data[times] == 1 else (">II", 12)
        scale, length = struct.unpack_from(layout, data, times + offset)
        entry = _box(data, *media, b"minf", b"stbl", b"stsd")[0] + 8
        (channels,) = struct.unpack_from(">H", data, entry + 24)
        (rate,) = struct.unpack_from(">H", data, entry + 32)
        found = length / scale, rate or scale, channels
    if found is None:
        raise _Unreadable
    return found


def _after_id3(data: bytes) -> int:
    """Where the audio starts: any format can have an ID3 tag in front."""
    if data[:3] != b"ID3" or len(data) < 10:
        return 0
    size = 0
    for byte in data[6:10]:
        size = size << 7 | byte & 0x7F
    return 10 + size + (10 if data[5] & 0x10 else 0)


def _measure(data: bytes) -> tuple[str, Measures]:
    start = _after_id3(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav", _wav(data)
    if data[start : start + 4] == b"fLaC":
        return "audio/flac", _flac(data, start)
    if data[4:8] == b"ftyp":
        return "audio/mp4", _mp4(data)
    if start or (data[0] == 0xFF and data[1:2] and data[1] & 0xE6 == 0xE2):
        return "audio/mpeg", _mp3(data, start)
    raise AudioFileError("Only MP3, WAV, FLAC or M4A files are accepted.")


def check_audio(file_name: str, data: bytes) -> CheckedAudio:
    if not data:
        raise AudioFileError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise AudioFileError("The file is larger than 50 MB.")
    damaged = "The audio could not be read. The file may be damaged."
    try:
        content_type, (seconds, rate, channels) = _measure(data)
    except (_Unreadable, struct.error, IndexError, ZeroDivisionError) as exc:
        raise AudioFileError(damaged) from exc
    duration_ms = round(seconds * 1000)
    if duration_ms <= 0 or rate <= 0 or channels <= 0:
        raise AudioFileError(damaged)
    if seconds > MAX_SECONDS:
        raise AudioFileError("The audio is longer than 24 hours.")
    return CheckedAudio(
        file_name=clean_file_name(file_name),
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        duration_ms=duration_ms,
        sample_rate=rate,
        channels=channels,
    )
