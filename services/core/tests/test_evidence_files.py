import hashlib
from uuid import UUID

import pytest
from ams_core.evidence_files import (
    MAX_BYTES,
    EvidenceFileError,
    belongs_to,
    check_upload,
    clean_file_name,
    storage_path,
)

WS = UUID("11111111-1111-1111-1111-111111111111")
TRACK = UUID("22222222-2222-2222-2222-222222222222")
FILE = UUID("33333333-3333-3333-3333-333333333333")
PDF = b"%PDF-1.7\n" + b"x" * 32
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (PDF, "application/pdf"),
        (PNG, "image/png"),
        (JPEG, "image/jpeg"),
        (b"Licence terms v3\n", "text/plain"),
    ],
)
def test_type_comes_from_the_content_not_the_name(data, expected):
    assert check_upload("anything.exe", data).content_type == expected


def test_records_size_and_sha256():
    checked = check_upload("licence.pdf", PDF)
    assert checked.size_bytes == len(PDF)
    assert checked.sha256 == hashlib.sha256(PDF).hexdigest()


@pytest.mark.parametrize("data", [b"", b"\x00\x01\x02\x03", b"\xff\xfe\xfd"])
def test_rejects_empty_and_unrecognised_content(data):
    with pytest.raises(EvidenceFileError):
        check_upload("x.bin", data)


def test_size_limit_is_inclusive():
    at_limit = b"%PDF-" + b"0" * (MAX_BYTES - 5)
    assert check_upload("a.pdf", at_limit).size_bytes == MAX_BYTES
    with pytest.raises(EvidenceFileError, match="10 MB"):
        check_upload("a.pdf", at_limit + b"0")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("licence.pdf", "licence.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\terms v2 (final).pdf", "terms v2 (final).pdf"),
        ("bad<name>.pdf", "bad_name_.pdf"),
        (".hidden", "hidden"),
        ("   ", "evidence"),
        ("a\nb.pdf", "a_b.pdf"),
    ],
)
def test_file_names_are_made_safe(raw, expected):
    assert clean_file_name(raw) == expected


def test_long_file_names_are_cut():
    assert len(clean_file_name("a" * 200 + ".pdf")) == 120


def test_storage_path_is_built_from_ids_and_detected_type():
    assert storage_path(WS, TRACK, FILE, "application/pdf") == f"evidence/{WS}/{TRACK}/{FILE}.pdf"


def test_belongs_to_only_accepts_a_file_directly_under_the_track():
    good = f"evidence/{WS}/{TRACK}/{FILE}.pdf"
    assert belongs_to(good, WS, TRACK)
    assert not belongs_to(good, UUID(int=1), TRACK)
    assert not belongs_to(good, WS, UUID(int=2))
    assert not belongs_to(f"evidence/{WS}/{TRACK}/../x.pdf", WS, TRACK)
    assert not belongs_to(f"evidence/{WS}/{TRACK}/", WS, TRACK)
