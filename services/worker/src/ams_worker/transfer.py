"""Moving files through signed links. Errors never mention a link: it is a secret."""

import hashlib
from typing import BinaryIO

import httpx
from ams_db.models import MediaAsset, PlaylistBackground

from ams_worker.errors import PermanentStepError, StepError


def _refused(status: int) -> bool:
    return 400 <= status < 500 and status not in (408, 429)


def download(
    http: httpx.Client,
    url: str,
    asset: MediaAsset | PlaylistBackground,
    file: BinaryIO,
    *,
    expired: str,
    what: str = "audio file",
) -> None:
    """Fetch exactly the file that was uploaded."""
    failed = f"The {what} could not be fetched from storage."
    digest, size = hashlib.sha256(), 0
    try:
        with http.stream("GET", url) as response:
            if _refused(response.status_code):
                raise PermanentStepError(expired)
            if response.status_code != 200:
                raise StepError(failed)
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > asset.size_bytes:
                    break
                digest.update(chunk)
                file.write(chunk)
    except (httpx.HTTPError, httpx.InvalidURL):
        raise StepError(failed) from None
    if size != asset.size_bytes or digest.hexdigest() != asset.sha256:
        raise PermanentStepError("The stored file is not the one that was uploaded.")


def upload(
    http: httpx.Client, url: str, file: BinaryIO, content_type: str, *, expired: str
) -> None:
    """Save the whole file. Safe to repeat: the link replaces what is there."""
    file.seek(0)
    try:
        response = http.put(
            url,
            content=file,
            headers={"Content-Type": content_type},
            timeout=httpx.Timeout(30, read=300),
        )
    except (httpx.HTTPError, httpx.InvalidURL):
        raise StepError("The video could not be saved to storage.") from None
    if response.status_code == 413:
        raise PermanentStepError("The video is larger than storage allows.")
    if _refused(response.status_code):
        raise PermanentStepError(expired)
    if response.status_code >= 300:
        raise StepError("The video could not be saved to storage.")
