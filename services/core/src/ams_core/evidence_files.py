"""Rules for evidence files. Pure logic with no I/O, so it is easy to test."""

import hashlib
import re
from dataclasses import dataclass
from uuid import UUID

MAX_BYTES = 10 * 1024 * 1024
_TEXT_SNIFF_BYTES = 8192

_SIGNATURES = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)
_EXTENSIONS = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "text/plain": ".txt",
}
_UNSAFE_NAME_CHARS = re.compile(r"[^\w .()\-]")


class EvidenceFileError(ValueError):
    """The file cannot be accepted. The message is safe to show to the user."""


@dataclass(frozen=True)
class CheckedFile:
    file_name: str
    content_type: str
    size_bytes: int
    sha256: str


def clean_file_name(raw: str) -> str:
    """Display name only: no folders, no odd characters, never empty."""
    name = raw.replace("\\", "/").rsplit("/", 1)[-1]
    name = _UNSAFE_NAME_CHARS.sub("_", name).strip(" .")
    return name[:120] or "evidence"


def _detect_type(data: bytes) -> str:
    for signature, content_type in _SIGNATURES:
        if data.startswith(signature):
            return content_type
    if b"\x00" not in data[:_TEXT_SNIFF_BYTES]:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            pass
        else:
            return "text/plain"
    raise EvidenceFileError("Only PDF, PNG, JPEG or plain-text files are accepted.")


def check_upload(file_name: str, data: bytes) -> CheckedFile:
    if not data:
        raise EvidenceFileError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise EvidenceFileError("The file is larger than 10 MB.")
    return CheckedFile(
        file_name=clean_file_name(file_name),
        content_type=_detect_type(data),
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def storage_path(workspace_id: UUID, track_id: UUID, file_id: UUID, content_type: str) -> str:
    return f"evidence/{workspace_id}/{track_id}/{file_id}{_EXTENSIONS[content_type]}"


def belongs_to(path: str, workspace_id: UUID, track_id: UUID) -> bool:
    """Defence in depth: only serve a file stored directly under this workspace and track."""
    prefix = f"evidence/{workspace_id}/{track_id}/"
    rest = path[len(prefix) :]
    return path.startswith(prefix) and bool(rest) and "/" not in rest and ".." not in rest
