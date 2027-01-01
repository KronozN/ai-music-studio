"""The picture shown while a track plays. FFmpeg often lacks text support, so Pillow draws it."""

from functools import lru_cache
from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

WIDTH, HEIGHT, MARGIN = 640, 360, 40
_FONT = Path(__file__).parent / "fonts" / "DejaVuSans.ttf"


@lru_cache
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(_FONT), size)


def _lines(text: str, size: int, limit: int) -> list[str]:
    """Break the text into at most `limit` lines that fit, ending in \u2026 if it was cut."""
    font, room = _font(size), WIDTH - 2 * MARGIN
    clean = "".join(c if c.isprintable() else " " for c in text[:300])
    lines, line = [], ""
    for word in clean.split():
        joined = f"{line} {word}".strip()
        if font.getlength(joined) <= room:
            line = joined
            continue
        if line:
            lines.append(line)
        while font.getlength(word) > room:  # one very long word
            cut = next(n for n in range(len(word), 0, -1) if font.getlength(word[:n]) <= room)
            lines.append(word[:cut])
            word = word[cut:]
        line = word
    if line:
        lines.append(line)
    if len(lines) > limit:
        last = lines[limit - 1]
        while last and font.getlength(last + "\u2026") > room:
            last = last[:-1]
        lines = [*lines[: limit - 1], last + "\u2026"]
    return lines


def plain_background() -> Image.Image:
    shade = Image.linear_gradient("L").resize((WIDTH, HEIGHT))
    return ImageOps.colorize(shade, black="#3b2a68", white="#0d0b18")


def picture_background(file: BinaryIO) -> Image.Image:
    """The picture cut to the video's shape, and darkened behind the text."""
    picture = Image.open(file, formats=["PNG", "JPEG"])
    picture.draft("RGB", (2 * WIDTH, 2 * HEIGHT))  # JPEG only: read a large photo at a smaller size
    upright = ImageOps.exif_transpose(picture)
    shrink = min(upright.width // (2 * WIDTH), upright.height // (2 * HEIGHT))
    if shrink > 1 and upright.mode in ("RGB", "RGBA", "L"):
        upright = upright.reduce(shrink)  # saves memory in the steps below
    if upright.has_transparency_data:
        layer = upright.convert("RGBA")
        upright = Image.alpha_composite(Image.new("RGBA", layer.size, "#0d0b18"), layer)
    fitted = ImageOps.fit(upright.convert("RGB"), (WIDTH, HEIGHT))
    return Image.blend(fitted, Image.new("RGB", fitted.size, "#000000"), 0.5)


def draw_card(
    file: BinaryIO,
    playlist: str,
    title: str,
    artist: str | None,
    number: int,
    total: int,
    background: Image.Image | None = None,
) -> None:
    image = background.copy() if background else plain_background()
    draw = ImageDraw.Draw(image)
    outline = 2 if background else 0  # a bright picture would hide the text

    def write(y: int, text: str, size: int, colour: str, limit: int = 1) -> int:
        for line in _lines(text, size, limit):
            draw.text(
                (MARGIN, y),
                line,
                font=_font(size),
                fill=colour,
                stroke_width=outline,
                stroke_fill="#000000",
            )
            y += round(size * 1.3)
        return y

    write(32, playlist, 16, "#c4b5fd")
    y = write(120, title, 32, "#ffffff", limit=3)
    if artist:
        write(y + 8, artist, 18, "#d4d4d8")
    write(HEIGHT - 52, f"PREVIEW \u00b7 {number} / {total}", 14, "#a1a1aa")
    image.save(file, "PNG")
