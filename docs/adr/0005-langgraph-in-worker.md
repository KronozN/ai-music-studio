# ADR-0005: LangGraph runs in the worker

- Status: Accepted
- Date: 2026-11-23

## Context
Production jobs are long-running and pause at human gates. API requests must stay short.

## Decision
- The API creates jobs and resumes paused ones. The worker runs the graphs.
- One graph per production job; thread_id is the job UUID.
- State persists in the Postgres checkpointer. Human gates are interrupts; the approve endpoint records the approval, then enqueues a resume task.
- services/api/app/agents stays thin (interfaces and schemas only). Agent code lives under services/worker.

## Consequences
- A worker restart does not lose a paused job.
- Checkpoint retention needs a cleanup job.

## Alternatives considered
- Running graphs inside API requests: rejected because of timeouts and resource use.

## Revisit when
Latency of resume tasks becomes a problem.
