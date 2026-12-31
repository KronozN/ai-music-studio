"""The one step of an AUDIO_CHECK job: fetch the file, measure it, and report (ADR-0027)."""

import hashlib
import tempfile
from dataclasses import asdict
from typing import BinaryIO

import httpx
from ams_core.audio_quality import assess
from ams_db.models import MediaAsset, ProductionJob, Track
from sqlalchemy import select

from ams_worker.config import settings
from ams_worker.context import StepContext
from ams_worker.errors import PermanentStepError, StepError
from ams_worker.ffmpeg import measure

_START_AGAIN = "The link to the audio file has expired. Start the check again."


def _download(http: httpx.Client, url: str, asset: MediaAsset, file: BinaryIO) -> None:
    """Fetch exactly the file that was uploaded. Errors never mention the link: it is a secret."""
    digest, size = hashlib.sha256(), 0
    try:
        with http.stream("GET", url) as response:
            if 400 <= response.status_code < 500 and response.status_code not in (408, 429):
                raise PermanentStepError(_START_AGAIN)
            if response.status_code != 200:
                raise StepError("The audio file could not be fetched from storage.")
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > asset.size_bytes:
                    break
                digest.update(chunk)
                file.write(chunk)
    except (httpx.HTTPError, httpx.InvalidURL):
        raise StepError("The audio file could not be fetched from storage.") from None
    if size != asset.size_bytes or digest.hexdigest() != asset.sha256:
        raise PermanentStepError("The stored file is not the one that was uploaded.")


def check(ctx: StepContext, http: httpx.Client) -> dict:
    with ctx.sessions() as db:
        row = db.execute(
            select(MediaAsset, ProductionJob.source_url, Track.removed_at)
            .join(ProductionJob, ProductionJob.media_asset_id == MediaAsset.id)
            .join(Track, Track.id == MediaAsset.track_id)
            .where(
                ProductionJob.id == ctx.job_id,
                ProductionJob.workspace_id == ctx.workspace_id,
                MediaAsset.workspace_id == ctx.workspace_id,
                Track.workspace_id == ctx.workspace_id,
            )
        ).one()
    asset, url, removed_at = row
    if removed_at is not None:
        raise PermanentStepError("This track was removed.")

    # This file has no name on the disk, so no copy can stay behind, even if the worker is killed.
    with tempfile.TemporaryFile() as file:
        _download(http, url, asset, file)
        measures = measure(
            file,
            asset.content_type,
            asset.duration_ms,
            ffmpeg=settings.ffmpeg_path,
            timeout=settings.audio_check_timeout_seconds,
        )
    verdict, findings = assess(measures)
    return {
        "verdict": verdict.value,
        "findings": [{"level": f.level.value, "message": f.message} for f in findings],
        **asdict(measures),
        "silences": [asdict(s) for s in measures.silences[:50]],
    }
