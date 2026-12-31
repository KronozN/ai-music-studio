"""The one step of an AUDIO_CHECK job: fetch the file, measure it, and report (ADR-0027)."""

import tempfile
from dataclasses import asdict

import httpx
from ams_core.audio_quality import assess
from ams_db.models import MediaAsset, ProductionJob, Track
from sqlalchemy import select

from ams_worker.config import settings
from ams_worker.context import StepContext
from ams_worker.errors import PermanentStepError
from ams_worker.ffmpeg import measure
from ams_worker.transfer import download

_START_AGAIN = "The link to the audio file has expired. Start the check again."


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
        download(http, url, asset, file, expired=_START_AGAIN)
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
