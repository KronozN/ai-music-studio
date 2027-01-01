"""Checks for uploaded pictures. Pillow may only open the two formats we accept."""

import hashlib
import io
import warnings
from dataclasses import dataclass

from ams_core.evidence_files import MAX_BYTES, clean_file_name
from PIL import Image

MIN_WIDTH, MIN_HEIGHT = 1280, 720
MAX_PIXELS = 40_000_000
_FORMATS = ("PNG", "JPEG")
# MPO is a JPEG with extra pictures inside, as some phones save it. Only the first one is used.
_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "MPO": "image/jpeg"}
_ORIENTATION = 0x0112


class ImageFileError(ValueError):
    """The picture cannot be accepted. The message is safe to show to the user."""


@dataclass(frozen=True)
class CheckedImage:
    file_name: str
    content_type: str
    size_bytes: int
    sha256: str
    width: int
    height: int


def check_image(file_name: str, data: bytes) -> CheckedImage:
    if not data:
        raise ImageFileError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise ImageFileError("The picture is larger than 10 MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)  # limited below
            image = Image.open(io.BytesIO(data), formats=_FORMATS)
            width, height = image.size
            if width * height > MAX_PIXELS:
                raise ImageFileError("The picture has more than 40 megapixels.")
            if image.getexif().get(_ORIENTATION) in (5, 6, 7, 8):  # a phone held upright
                width, height = height, width
            # Browsers play an animation, but the video would show a still nobody reviewed.
            if image.format == "PNG" and image.is_animated:
                raise ImageFileError("Animated pictures are not accepted. Use a still one.")
            if image.mode.startswith(("I", "F")):
                raise ImageFileError("Save the picture with 8 bits per channel and try again.")
            content_type = _TYPES[image.format]
            image.draft("RGB", (MIN_WIDTH, MIN_HEIGHT))  # JPEG: read it small, but to the end
            image.load()
    except ImageFileError:
        raise
    except Exception as exc:  # Pillow raises many kinds of error for damaged files
        raise ImageFileError("Only undamaged PNG or JPEG pictures are accepted.") from exc
    if width < MIN_WIDTH or height < MIN_HEIGHT:
        raise ImageFileError(
            f"The picture must be at least {MIN_WIDTH} x {MIN_HEIGHT} pixels "
            f"(this one is {width} x {height})."
        )
    return CheckedImage(
        file_name=clean_file_name(file_name),
        content_type=content_type,
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        width=width,
        height=height,
    )
