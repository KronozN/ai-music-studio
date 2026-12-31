"""Reads what an audio file says about itself: title, artist, copyright and so on.

Anyone can write anything into these fields, so they are only suggestions for a person to check.
A damaged tag gives fewer suggestions, never an error.
"""

import re
import struct

from ams_core.planning import clean_text

from app.services.audio_files import AudioFileError, Unreadable, after_id3, box, boxes

_MAX_PARTS = 2_000
_MAX_VALUES = 200
_MAX_BYTES = 2_048  # of one value: more than the longest one kept, in any encoding
_LIMITS = {"copyright": 500, "licence": 500, "licence_url": 500}  # other fields: 200

_ID3 = {
    "TIT2": "title",
    "TT2": "title",
    "TPE1": "artist",
    "TP1": "artist",
    "TALB": "album",
    "TAL": "album",
    "TCOP": "copyright",
    "TCR": "copyright",
    "TPUB": "publisher",
    "TPB": "publisher",
    "TSRC": "isrc",
    "TRC": "isrc",
    "WCOP": "licence_url",
    "WCP": "licence_url",
}
_NAMED = {  # FLAC comments and free-form ID3 fields
    "TITLE": "title",
    "ARTIST": "artist",
    "ALBUM": "album",
    "COPYRIGHT": "copyright",
    "ORGANIZATION": "publisher",
    "LABEL": "publisher",
    "PUBLISHER": "publisher",
    "ISRC": "isrc",
    "LICENSE": "licence",
    "LICENCE": "licence",
}
_RIFF = {b"INAM": "title", b"IART": "artist", b"IPRD": "album", b"ICOP": "copyright"}
_MP4 = {b"\xa9nam": "title", b"\xa9ART": "artist", b"\xa9alb": "album", b"cprt": "copyright"}
_ENCODINGS = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}

Found = list[tuple[str, str]]


def _utf8_or_windows(raw: bytes) -> str:
    """WAV does not say how its text is encoded; Windows tools often use cp1252."""
    try:
        return raw[:_MAX_BYTES].decode("utf-8")
    except UnicodeDecodeError as exc:
        if exc.start > _MAX_BYTES - 4:  # only the cut itself broke a character
            return raw[:_MAX_BYTES].decode("utf-8", "ignore")
        return raw[:_MAX_BYTES].decode("cp1252", "replace")


def _syncsafe(raw: bytes) -> int:
    size = 0
    for byte in raw:
        size = size << 7 | byte & 0x7F
    return size


def _id3(data: bytes, found: Found) -> None:
    if data[:3] != b"ID3":
        return
    major, flags = data[3], data[5]
    body = data[10 : 10 + _syncsafe(data[6:10])]
    if flags & 0x80 and major < 4:
        body = body.replace(b"\xff\0", b"\xff")
    pos = 0
    if flags & 0x40 and major > 2:
        pos = _syncsafe(body[:4]) if major == 4 else 4 + int.from_bytes(body[:4])
    id_size, head = (3, 6) if major == 2 else (4, 10)
    for _ in range(_MAX_PARTS):
        name = body[pos : pos + id_size].decode("latin-1").strip("\0")
        if len(name) < id_size:
            return
        raw = body[pos + id_size : pos + 2 * id_size]
        size = _syncsafe(raw) if major == 4 else int.from_bytes(raw)
        content = body[pos + head : pos + head + min(size, _MAX_BYTES)]
        frame_flags = body[pos + 9] if major > 2 else 0
        pos += head + size
        if name not in _ID3 and name not in ("TXXX", "TXX"):
            continue
        if frame_flags & (0x0C if major == 4 else 0xC0):
            continue  # compressed or encrypted
        if major == 4 and frame_flags & 0x01:
            content = content[4:]
        if major == 4 and (frame_flags & 0x02 or flags & 0x80):
            content = content.replace(b"\xff\0", b"\xff")
        if name.startswith("W"):
            found.append((_ID3[name], content.decode("latin-1")))
            continue
        if not content:
            continue
        text = content[1:].decode(_ENCODINGS.get(content[0], "latin-1"), "replace")
        if name.startswith("TX"):
            label, _, text = text.partition("\0")
            field = _NAMED.get(label.strip().upper())
        else:
            field = _ID3[name]
        if field:
            found.append((field, "; ".join(p.strip("\ufeff ") for p in text.split("\0") if p)))


def _id3v1(data: bytes, found: Found) -> None:
    tail = data[-128:]
    if tail[:3] == b"TAG":
        for field, start in (("title", 3), ("artist", 33), ("album", 63)):
            found.append((field, tail[start : start + 30].split(b"\0")[0].decode("latin-1")))


def _wav(data: bytes, found: Found) -> None:
    pos = 12
    for _ in range(_MAX_PARTS):
        name, size = struct.unpack_from("<4sI", data, pos)
        start, end = pos + 8, min(pos + 8 + size, len(data))
        if name in (b"id3 ", b"ID3 "):
            _id3(data[start:end], found)
        elif name == b"LIST" and data[start : start + 4] == b"INFO":
            item = start + 4
            for _ in range(_MAX_PARTS):
                if item + 8 > end:
                    break
                key, length = struct.unpack_from("<4sI", data, item)
                if key in _RIFF:
                    raw = data[item + 8 : min(item + 8 + min(length, _MAX_BYTES), end)].split(
                        b"\0"
                    )[0]
                    found.append((_RIFF[key], _utf8_or_windows(raw)))
                item += 8 + length + length % 2
        pos += 8 + size + size % 2


def _flac(data: bytes, start: int, found: Found) -> None:
    pos = start + 4
    for _ in range(128):
        kind, size = data[pos], int.from_bytes(data[pos + 1 : pos + 4])
        pos += 4
        if kind & 0x7F == 4:
            block = data[pos : pos + size]
            (vendor,) = struct.unpack_from("<I", block)
            (count,) = struct.unpack_from("<I", block, 4 + vendor)
            at = 8 + vendor
            for _ in range(min(count, _MAX_PARTS)):
                (length,) = struct.unpack_from("<I", block, at)
                key, _, value = block[at + 4 : at + 4 + length][:_MAX_BYTES].partition(b"=")
                field = _NAMED.get(key.decode("latin-1").upper())
                if field:
                    found.append((field, value.decode("utf-8", "replace")))
                at += 4 + length
        if kind & 0x80:
            return
        pos += size


def _mp4(data: bytes, found: Found) -> None:
    start, end = box(data, 0, len(data), b"moov", b"udta", b"meta")
    start, end = box(data, start + 4, end, b"ilst")
    for name, body, stop in boxes(data, start, end):
        if name in _MP4:
            at, to = box(data, body, stop, b"data")
            found.append(
                (_MP4[name], data[at + 8 : min(to, at + 8 + _MAX_BYTES)].decode("utf-8", "replace"))
            )


def _read(data: bytes, found: Found) -> None:
    start = after_id3(data)
    if data[:4] == b"RIFF":
        _wav(data, found)
    elif data[4:8] == b"ftyp":
        _mp4(data, found)
    elif data[start : start + 4] == b"fLaC":
        _flac(data, start, found)
        _id3(data, found)
    else:
        _id3(data, found)
        _id3v1(data, found)


def read_tags(data: bytes) -> dict[str, str]:
    """The first usable value of each field. Empty when the file says nothing."""
    found: Found = []
    try:
        _read(data, found)
    except (AudioFileError, Unreadable, struct.error, IndexError, ValueError):
        pass  # keep whatever was read before the damage
    tags: dict[str, str] = {}
    for field, value in found[:_MAX_VALUES]:
        value = re.sub(r"\s+", " ", clean_text(value)).strip()[: _LIMITS.get(field, 200)]
        if value:
            tags.setdefault(field, value)
    return tags
