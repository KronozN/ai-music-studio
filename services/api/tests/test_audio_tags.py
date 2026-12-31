import struct
import time

import pytest
from test_audio_files import box, flac, m4a, mp3, wav

from app.services.audio_files import check_audio
from app.services.audio_tags import read_tags


def syncsafe(n):
    return bytes([n >> 21 & 127, n >> 14 & 127, n >> 7 & 127, n & 127])


def frame(name, content, major=4):
    size = syncsafe(len(content)) if major == 4 else struct.pack(">I", len(content))
    return name + size + b"\0\0" + content


def id3(*frames, major=4, flags=0):
    body = b"".join(frames) + b"\0" * 10
    return b"ID3" + bytes([major, 0, flags]) + syncsafe(len(body)) + body


def comments(*pairs):
    items = [p.encode() for p in pairs]
    body = struct.pack("<I", 4) + b"test" + struct.pack("<I", len(items))
    body += b"".join(struct.pack("<I", len(i)) + i for i in items)
    data = bytearray(flac())
    data[4] &= 0x7F  # the first block is no longer the last
    return bytes(data[:42]) + b"\x84" + len(body).to_bytes(3) + body


def info(*pairs):
    items = b"".join(k + struct.pack("<I", len(v)) + v + b"\0" * (len(v) % 2) for k, v in pairs)
    data = wav()
    return data[:36] + b"LIST" + struct.pack("<I", 4 + len(items)) + b"INFO" + items + data[36:]


def m4a_with(name, value):
    item = box(name, box(b"data", b"\0\0\0\1\0\0\0\0", value))
    udta = box(b"udta", box(b"meta", b"\0" * 4, box(b"ilst", item)))
    plain = m4a()
    at = plain.index(b"moov") - 4
    size = struct.unpack_from(">I", plain, at)[0]
    moov = plain[at + 8 : at + size] + udta
    return plain[:at] + box(b"moov", moov) + plain[at + size :]


def test_id3_text_in_every_encoding():
    data = id3(
        frame(b"TIT2", b"\3" + "Ålesund".encode()),
        frame(b"TPE1", b"\1" + "Ana".encode("utf-16")),
        frame(b"TALB", b"\2" + "Night".encode("utf-16-be")),
        frame(b"TCOP", b"\0\xa9 2024 Acme"),
        frame(b"TXXX", b"\3LICENSE\0CC BY 4.0"),
        frame(b"WCOP", b"https://example.com/terms"),
        frame(b"TSRC", b"\3AUABC2400001"),
    ) + mp3(200)
    assert read_tags(data) == {
        "title": "Ålesund",
        "artist": "Ana",
        "album": "Night",
        "copyright": "© 2024 Acme",
        "licence": "CC BY 4.0",
        "licence_url": "https://example.com/terms",
        "isrc": "AUABC2400001",
    }
    assert check_audio("a.mp3", data).duration_ms == 5224


def test_older_id3_versions():
    v3 = id3(frame(b"TIT2", b"\0" + b"x" * 200, 3), frame(b"TPE1", b"\0Ana", 3), major=3)
    assert read_tags(v3 + mp3(2))["artist"] == "Ana"
    v2 = b"ID3\2\0\0" + syncsafe(20) + b"TT2\0\0\5\0Dawn" + b"\0" * 9
    assert read_tags(v2 + mp3(2)) == {"title": "Dawn"}
    v1 = mp3(2) + b"TAG" + b"Dawn".ljust(30, b"\0") + b"Ana".ljust(30, b"\0") + b"\0" * 65
    assert read_tags(v1) == {"title": "Dawn", "artist": "Ana"}


@pytest.mark.parametrize(
    "data",
    [
        comments("title=Dawn", "COPYRIGHT=2024 Acme"),
        info((b"INAM", b"Dawn\0"), (b"ICOP", b"2024 Acme")),
        m4a_with(b"\xa9nam", b"Dawn"),
    ],
    ids=["flac", "wav", "m4a"],
)
def test_the_other_formats(data):
    check_audio("a", data)
    tags = read_tags(data)
    assert tags["title"] == "Dawn"
    assert tags.get("copyright", "2024 Acme") == "2024 Acme"


def test_nothing_is_invented_and_damage_is_not_an_error():
    assert read_tags(mp3(200)) == read_tags(wav()) == read_tags(flac()) == read_tags(m4a()) == {}
    whole = id3(frame(b"TIT2", b"\3Dawn"), frame(b"TPE1", b"\3Ana")) + mp3(2)
    for data in (whole, comments("title=Dawn"), info((b"INAM", b"Dawn")), m4a_with(b"cprt", b"x")):
        for cut in range(0, min(len(data), 400), 3):
            read_tags(data[:cut])
    assert read_tags(id3(frame(b"TIT2", b"\3  a\0b\x07  c ")) + mp3(2)) == {"title": "a; b c"}
    assert len(read_tags(id3(frame(b"TIT2", b"\3" + b"x" * 5000)) + mp3(2))["title"]) == 200


def test_wav_text_from_windows_tools():
    data = info((b"IART", "Björk".encode("cp1252")), (b"ICOP", "© 2024".encode("cp1252")))
    assert read_tags(data) == {"artist": "Björk", "copyright": "© 2024"}
    assert read_tags(info((b"IART", "Björk".encode()))) == {"artist": "Björk"}
    assert read_tags(info((b"IART", b"a" + "é".encode() * 2000)))["artist"] == "a" + "é" * 199


@pytest.mark.parametrize("filler", [b"ab\0", b"\0", b" "])
def test_one_huge_value_cannot_keep_the_server_busy(filler):
    data = id3(frame(b"TIT2", b"\3" + filler * (45_000_000 // len(filler)))) + mp3(2)
    started = time.process_time()
    read_tags(data)
    assert time.process_time() - started < 1


def test_a_crafted_tag_cannot_keep_the_server_busy():
    frames = frame(b"TIT2", b"\3x") * 2_000_000
    started = time.process_time()
    read_tags(id3(frames[:20_000_000]))
    assert time.process_time() - started < 1
