# ADR-0008: Celery and Redis with Postgres as the source of truth

- Status: Accepted
- Date: 2026-11-23

## Context
Celery's Redis transport redelivers tasks that are not acknowledged within the visibility timeout (default one hour). A long render could be executed again.

## Decision
- Celery with Redis as transport only. Job and stage state live in Postgres. Results are not stored in Redis.
- acks_late on, reject on worker loss, prefetch multiplier 1, visibility timeout longer than the longest render (sized from measurements).
- Stages are idempotent: job_stages is unique on (job, stage, attempt); asset keys are deterministic; the YouTube resumable session URI is stored before bytes are sent.
- Video queue concurrency is 1.

## Consequences
- Redelivered tasks find completed work and return it.
- A very long timeout slows recovery from a hard crash.

## Alternatives considered
- Other queues: not needed at this scale; the README names Celery.

## Revisit when
Render times or volume outgrow a single video worker.
