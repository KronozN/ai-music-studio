# ADR-0022: Worker dispatch from Postgres, with stage leases

- Status: Proposed
- Date: 2026-12-31

## Context
ADR-0008 makes Postgres the source of truth and Redis transport only. ADR-0005 has the API enqueue work after saving it, but a job saved while Redis is down would then never start. ADR-0020 left open how an abandoned stage is detected.

## Decision
- The API only writes to Postgres. It does not depend on Celery or Redis. This refines ADR-0005: the sweep below enqueues new and resumed jobs.
- The worker sweeps every few seconds and queues every job that is PENDING, APPROVED, or PROCESSING with no running stage. Messages carry a job ID and expire if unread.
- Before each step the worker locks the job row and saves a stage row. A repeated message finds the step taken and does nothing.
- A running stage holds a lease that its worker renews. When the lease runs out, the sweep marks the stage FAILED and the job continues with a new attempt. A late result from the old worker is discarded.
- A failing step is retried `JOB_MAX_RETRIES` times, then the job is FAILED. A person can retry it, which grants a fresh set of attempts.
- Pipelines (steps and review gates) are defined in `ams_core.jobs`. A LangGraph graph will run inside a step or replace the steps of an agent job when the first agent arrives.
- `PIPELINE_CHECK` is a job kind with no AI and no cost, used to prove the pipeline.

## Consequences
- A Redis outage delays jobs but never loses them. A job starts up to one sweep interval late.
- A step can run more than once, so handlers must be safe to repeat. Paid calls need their own idempotency.
- Exactly one worker should run the embedded scheduler (`--beat`). More would only cause extra, harmless sweeps.
- Error text shown to users names only the error type. Details stay in the worker's log.

## Alternatives considered
- Enqueue from the API with a sweep as backup: rejected because it adds a dependency to the API to save a few seconds.
- Relying on Redis redelivery after a crash: rejected because it waits for the visibility timeout, which is hours.

## Revisit when
A start delay of a few seconds matters, or the sweep becomes slow.
