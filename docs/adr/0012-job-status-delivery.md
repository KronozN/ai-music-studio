# ADR-0012: Polling for job status first

- Status: Accepted
- Date: 2026-11-23

## Context
The README allows polling or Supabase Realtime for job progress.

## Decision
- The frontend polls the job endpoint every few seconds while a job is active and backs off when it is idle or paused at a gate.
- Realtime is considered later only if polling cost or latency becomes a problem.

## Consequences
- No extra infrastructure in the MVP.
- Updates lag by up to the polling interval.

## Alternatives considered
- Realtime from the start: rejected as unnecessary complexity for one-user use.

## Revisit when
Several users watch the same job or polling load becomes noticeable.
