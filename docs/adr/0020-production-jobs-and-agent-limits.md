# ADR-0020: Production jobs, stages and limits on agents

- Status: Proposed
- Date: 2026-12-31

## Context
ADR-0005 puts agents in the worker and ADR-0008 makes Postgres the source of truth for job state. Neither defines the tables, which moves between statuses are legal, or what an agent may do. In a single-member workspace a person may approve their own rights submission (ADR-0016), so an agent acting with that person's role could approve its own work.

## Decision
- `production_jobs` holds one row per job and `job_stages` one row per attempt at a stage. Both carry workspace_id, composite foreign keys and RLS (ADR-0015).
- Status names and legal transitions live in `ams_core.jobs`, so the API and worker share them. Approving or rejecting a review, and retrying a failed job, can only be done by a person.
- An agent does not inherit the requester's role. It has `AGENT_PERMISSIONS`: READ and EDIT_CONTENT, never REVIEW_RIGHTS, REQUEST_RENDER or PUBLISH.
- The job records the verified person who requested it. Work inside it is attributed to the job's stage.
- Creating a job needs an idempotency key, unique per workspace. A stage that is running or completed cannot be started again.
- Every job has a spending cap in AUD. The worker checks it before each paid call.

## Consequences
- A redelivered message cannot run a stage twice at once.
- If a worker crashes, its stage stays PROCESSING. The worker must mark it FAILED before trying again, so it needs a rule for detecting abandoned stages.
- Each new job kind needs a migration to extend the kind check.
- `agent_runs` (prompts, outputs, tokens) arrives with the first agent, when its shape is known.

## Alternatives considered
- Agents acting with the requester's role: rejected because an OWNER's agent could approve rights or publish.
- A fake user or membership per agent: rejected because it would count as a second member and change the separation-of-duties rule.

## Revisit when
An agent needs to submit rights records, or a job needs to repeat a completed stage.
