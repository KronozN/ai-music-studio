"""The Celery app. The queue only carries job IDs; losing or repeating a message is harmless."""

import logging
from functools import lru_cache
from uuid import UUID

from celery import Celery
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from ams_worker.config import settings
from ams_worker.handlers import make_handlers
from ams_worker.huggingface import HuggingFacePlanner
from ams_worker.providers import FakePlanner, PlannerProvider
from ams_worker.runner import Runner

# Celery logs two lines per task, and the sweep runs every few seconds. The runner logs the jobs.
# httpx logs full addresses, and a signed link to an audio file is a secret.
for name in ("celery.worker.strategy", "celery.app.trace", "httpx"):
    logging.getLogger(name).setLevel(logging.WARNING)

app = Celery("ams", broker=settings.celery_broker_url)
app.conf.update(
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_soft_shutdown_timeout=10,
    worker_cancel_long_running_tasks_on_connection_loss=False,  # Postgres already guards the work
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": settings.render_visibility_timeout_seconds},
    beat_schedule={
        "sweep": {
            "task": "ams.sweep",
            "schedule": settings.job_sweep_seconds,
            # A sweep that could not start in time is pointless: the next one covers it.
            "options": {"expires": settings.job_sweep_seconds},
        }
    },
)


def planner_provider() -> PlannerProvider:
    if settings.llm_provider == "huggingface":
        return HuggingFacePlanner(settings.llm_api_key, settings.llm_host, settings.usd_to_aud)
    return FakePlanner()


@lru_cache
def runner() -> Runner:
    """Created on first use, so each worker process opens its own connections after the fork."""
    engine = create_engine(settings.database_url, pool_pre_ping=True, hide_parameters=True)
    return Runner(
        sessionmaker(bind=engine, autoflush=False, expire_on_commit=False),
        make_handlers(planner_provider()),
        lease_seconds=settings.job_lease_seconds,
        max_retries=settings.job_max_retries,
    )


@app.task(name="ams.sweep")
def sweep() -> None:
    for job_id in runner().sweep():
        # An unread message expires, so a busy worker never builds up duplicates.
        run_job.apply_async((str(job_id),), expires=settings.job_sweep_seconds * 2)


@app.task(name="ams.run_job")
def run_job(job_id: str) -> None:
    runner().run(UUID(job_id))
