"""The first step of a RENDER_PREVIEW job: a small video of the playlist (ADR-0028)."""

import logging
import math
import os
import tempfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass
from shutil import disk_usage
from typing import BinaryIO
from uuid import UUID

import httpx
from ams_core.enums import RightsStatus
from ams_core.jobs import JobStatus
from ams_db.models import (
    MediaAsset,
    Playlist,
    PlaylistBackground,
    ProductionJob,
    RenderRequest,
    Track,
)
from PIL import Image
from sqlalchemy import select

from ams_worker.cards import draw_card, picture_background, plain_background
from ams_worker.config import settings
from ams_worker.context import StepContext
from ams_worker.errors import PermanentStepError, StepError
from ams_worker.ffmpeg import DEMUXERS, run
from ams_worker.transfer import download, upload

logger = logging.getLogger(__name__)

FRAME_MS = 200  # five pictures a second is plenty for a still
MAX_BYTES = 50 * 1024 * 1024
_PLANNED_BYTES = 42_000_000  # leaves room for error below MAX_BYTES
_PICTURE_BPS = 12_000
_FREE_BYTES = 300_000_000
_RATE = 44_100
_PEAK = 0.891  # -1 dBTP; only a safety net, because the gain already respects it
_EXPIRED = "The links for this preview have expired. Make a new preview."


@dataclass(frozen=True)
class Part:
    title: str
    artist: str | None
    asset: MediaAsset
    gain_db: float
    start_ms: int
    length_ms: int  # a whole number of pictures, so sound and picture stay together


def _load(
    ctx: StepContext,
) -> tuple[RenderRequest, str, list[Part], PlaylistBackground | None]:
    """What to render. Fails if anything in it is no longer exactly what was approved."""
    with ctx.sessions() as db:
        status = db.scalar(select(ProductionJob.status).where(ProductionJob.id == ctx.job_id))
        if status != JobStatus.PROCESSING.value:
            raise PermanentStepError("This job was cancelled.")
        request, playlist = db.execute(
            select(RenderRequest, Playlist.name)
            .join(Playlist, Playlist.id == RenderRequest.playlist_id)
            .where(
                RenderRequest.job_id == ctx.job_id,
                RenderRequest.workspace_id == ctx.workspace_id,
                Playlist.workspace_id == ctx.workspace_id,
            )
        ).one()
        ids = [UUID(item["track_id"]) for item in request.manifest]
        tracks = {
            t.id: t
            for t in db.scalars(
                select(Track).where(
                    Track.workspace_id == ctx.workspace_id,
                    Track.id.in_(ids),
                    Track.removed_at.is_(None),
                )
            )
        }
        parts: list[Part] = []
        start = 0
        for track_id, item in zip(ids, request.manifest, strict=True):
            track = tracks.get(track_id)
            if (
                track is None
                or track.effective_rights_status != RightsStatus.APPROVED.value
                or track.audio is None
                or track.audio.id != item["audio_id"]
            ):
                raise PermanentStepError(
                    f"\u201c{item['title']}\u201d has changed since this preview was requested. "
                    "Make a new preview."
                )
            length = math.ceil(item["duration_ms"] / FRAME_MS) * FRAME_MS
            parts.append(
                Part(
                    title=item["title"],
                    artist=track.artist_or_provider,
                    asset=track.audio,
                    gain_db=item["gain_db"],
                    start_ms=start,
                    length_ms=length,
                )
            )
            start += length
        picture = None
        if request.background_id is not None:
            picture = db.scalar(
                select(PlaylistBackground).where(
                    PlaylistBackground.workspace_id == ctx.workspace_id,
                    PlaylistBackground.id == request.background_id,
                    PlaylistBackground.removed_at.is_(None),
                    PlaylistBackground.status == RightsStatus.APPROVED.value,
                )
            )
            if picture is None:
                raise PermanentStepError(
                    "The background picture was rejected or removed. Make a new preview."
                )
        return request, playlist, parts, picture


def _background(
    http: httpx.Client, request: RenderRequest, picture: PlaylistBackground
) -> Image.Image:
    with tempfile.TemporaryFile() as file:
        link = request.links["background"]
        download(http, link, picture, file, expired=_EXPIRED, what="background picture")
        file.seek(0)
        try:
            return picture_background(file)
        except Exception as exc:  # Pillow raises many kinds of error for damaged files
            raise PermanentStepError("The background picture could not be read.") from exc


def _run(command: list[str], failure: str, **options) -> None:
    log: deque[str] = deque(maxlen=20)
    code = run(
        [settings.ffmpeg_path, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *command],
        log.append,
        timeout=settings.render_timeout_seconds,
        too_slow="Making this video took too long, so it was stopped.",
        **options,
    )
    if code:
        logger.error("FFmpeg exited with %s: %s", code, "".join(log))
        raise PermanentStepError(failure)


def _write_sound(part: Part, source: BinaryIO, out: BinaryIO) -> None:
    """Write exactly this part's length of plain stereo sound.

    Each track is decoded on its own: some files change format half-way, which would upset
    everything else in a shared run.
    """
    seconds = part.length_ms / 1000
    fade_in, fade_out = min(0.5, seconds / 4), min(2.0, seconds / 4)
    filters = (
        f"aresample={_RATE},aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"volume={part.gain_db}dB,alimiter=limit={_PEAK}:level=disabled,"
        f"afade=t=in:d={fade_in},afade=t=out:st={seconds - fade_out}:d={fade_out}"
    )
    with tempfile.TemporaryFile() as pcm:
        _run(
            [
                "-protocol_whitelist", "file", "-f", DEMUXERS[part.asset.content_type],
                "-i", "/dev/stdin", "-map", "0:a:0", "-af", filters, "-t", str(seconds),
                "-ar", str(_RATE), "-ac", "2", "-f", "s16le", f"/dev/fd/{pcm.fileno()}",
            ],
            f"\u201c{part.title}\u201d could not be decoded.",
            stdin=source,
            pass_fds=[pcm.fileno()],
        )  # fmt: skip
        pcm.seek(0)
        left = _pcm_bytes(part)
        while left and (chunk := pcm.read(min(left, 1 << 20))):
            out.write(chunk)
            left -= len(chunk)
    while left:  # the file was a little shorter than expected
        chunk = bytes(min(left, 1 << 20))
        out.write(chunk)
        left -= len(chunk)


def _pcm_bytes(part: Part) -> int:
    return part.length_ms * _RATE // 1000 * 4


def _make_video(
    parts: list[Part], sounds: list[BinaryIO], cards: list[BinaryIO], out: BinaryIO
) -> None:
    """One FFmpeg makes the video while the tracks are decoded into it, one after another."""
    command = ["-f", "s16le", "-ar", str(_RATE), "-ac", "2", "-i", "/dev/stdin"]
    for part, card in zip(parts, cards, strict=True):
        command += [
            "-protocol_whitelist", "file", "-f", "png_pipe", "-loop", "1",
            "-framerate", str(1000 // FRAME_MS), "-t", str(part.length_ms / 1000),
            "-i", f"/dev/fd/{card.fileno()}",
        ]  # fmt: skip
    pictures = "".join(f"[{i}:v:0]" for i in range(1, len(parts) + 1))
    seconds = sum(p.length_ms for p in parts) / 1000
    # Long playlists get a lower sound quality, so that the video fits in storage.
    audio_bps = max(32_000, min(96_000, int(_PLANNED_BYTES * 8 / seconds) - _PICTURE_BPS))
    command += [
        "-filter_complex", f"{pictures}concat=n={len(parts)}:v=1:a=0,format=yuv420p,setsar=1[v]",
        "-map", "[v]", "-map", "0:a:0",
        "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "30", "-g", "600",
        "-c:a", "aac", "-b:a", str(audio_bps), "-f", "mp4", f"/dev/fd/{out.fileno()}",
    ]  # fmt: skip

    read_end, write_end = os.pipe()

    def encode() -> None:
        # Closing the reading end ends a write that waits for an FFmpeg that has stopped.
        with os.fdopen(read_end, "rb") as sound:
            _run(
                command,
                "FFmpeg on the worker could not make this video.",
                stdin=sound,
                pass_fds=[f.fileno() for f in (*cards, out)],
            )

    with ThreadPoolExecutor(1) as pool:
        encoding = pool.submit(encode)
        try:
            with os.fdopen(write_end, "wb") as pipe:
                for part, sound in zip(parts, sounds, strict=True):
                    _write_sound(part, sound, pipe)
        except BrokenPipeError:
            pass  # the encoder stopped, and its own error says why
        encoding.result()


def render(ctx: StepContext, http: httpx.Client) -> dict:
    request, playlist, parts, picture = _load(ctx)
    needed = _FREE_BYTES + sum(p.asset.size_bytes for p in parts) + max(map(_pcm_bytes, parts))
    if disk_usage(tempfile.gettempdir()).free < needed:
        raise StepError("The worker does not have enough free disk space.", retry_after=60)

    background = _background(http, request, picture) if picture else plain_background()
    # These files have no name on the disk, so no copy can stay behind (ADR-0027).
    with ExitStack() as files:
        sounds, cards = [], []
        for number, part in enumerate(parts, start=1):
            sound = files.enter_context(tempfile.TemporaryFile())
            link = request.links["audio"][str(part.asset.id)]
            download(http, link, part.asset, sound, expired=_EXPIRED)
            card = files.enter_context(tempfile.TemporaryFile())
            draw_card(card, playlist, part.title, part.artist, number, len(parts), background)
            for file in (sound, card):
                file.flush()
                file.seek(0)
            sounds.append(sound)
            cards.append(card)
        out = files.enter_context(tempfile.TemporaryFile())
        _make_video(parts, sounds, cards, out)

        size = out.seek(0, 2)
        if size == 0:
            raise StepError("FFmpeg made an empty video.")
        if size > MAX_BYTES:
            raise PermanentStepError("The video is larger than 50 MB. Use fewer tracks.")
        _load(ctx)  # rights may have been withdrawn while the video was being made
        upload(http, request.links["video"], out, "video/mp4", expired=_EXPIRED)

    return {
        "render_request_id": str(request.id),
        "size_bytes": size,
        "duration_ms": sum(p.length_ms for p in parts),
        "chapters": [{"title": p.title, "start_ms": p.start_ms} for p in parts],
    }
