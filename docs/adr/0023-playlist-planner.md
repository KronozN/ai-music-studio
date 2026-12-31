# ADR-0023: Playlist planner with replaceable providers

- Status: Accepted
- Date: 2026-12-31

## Context
The first agent proposes which library tracks a playlist should hold and in what order. Its answers are untrusted, a paid call can fail after it was charged, and the playlist can change while a plan waits for review.

## Decision
- `PLAYLIST_PLAN` runs plan, review, apply. Only `apply` changes the playlist, and only after a person approves.
- A provider receives a brief and the workspace's tracks and returns track IDs. `ams_core.planning` checks the answer in code: known tracks only, no repeats, not empty. REJECTED tracks are never offered.
- A plan has to add up, so tracks without a length are left out, and a playlist that already holds one cannot be planned until its length is added. The API and the worker both check this.
- `LLM_PROVIDER` picks the provider. `fake` is the only one so far: no AI, no network, no cost, and the web app labels its plans.
- Before a paid call the worker saves its highest possible cost on the stage, and replaces it with the real cost afterwards. A call with an unknown result keeps the full amount.
- `apply` replaces the playlist's tracks in one transaction. It stops if the playlist is no longer the one the reviewer saw, or a planned track was rejected. If the plan is already in place it does nothing.
- A step can fail with a message that is safe to show, and can say that trying again is pointless.
- One model call needs no graph, so LangGraph (ADR-0005) waits for an agent with several steps of its own. The job tables hold the state and the review pause.

## Consequences
- Adding a provider means one class and a settings value.
- Failed paid calls use up the cap, so a job can stop early rather than overspend.
- `agent_runs` (ADR-0020) arrives with the first paid provider, when there are prompts and tokens to record.

## Alternatives considered
- Merging a plan into a changed playlist: rejected because the result would not be what the reviewer approved.
- Refunding the reserved cost when a call fails: rejected because the provider may still have charged for it.

## Revisit when
A provider needs several calls per plan, or libraries become too large to send whole.
