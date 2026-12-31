# ADR-0024: Qwen3.8 27B through Hugging Face

- Status: Accepted
- Date: 2026-12-31

## Context
ADR-0023 left the planner with a fake provider. The project owner chose Qwen3.8 27B and has a Hugging Face account. The model is too large for the development machine, so it runs on a paid host.

## Decision
- `LLM_PROVIDER=huggingface` sends plans to Hugging Face Inference Providers. `fake` stays the default, so nothing is paid for by accident.
- The host is named in every request, so the router cannot choose another. Only hosts whose price and data policy were checked are allowed. Parasail is the first: it states that it does not train on inputs or outputs.
- The request holds the playlist's brief and each track's title, artist, length and rights status. Tracks are numbered: no IDs, people or evidence are sent.
- The answer must match a JSON schema and is checked again in code. The model's text is never trusted.
- A request's highest cost is its size in bytes, counted as tokens, plus the output limit. Prices are in US dollars, converted at a deliberately high rate (`USD_TO_AUD`).
- Each call is sent once. The job decides whether another try fits the cap. Refused requests cost nothing; timeouts and server errors keep the reserved amount.
- A busy or failing service is given time: the job waits as long as `Retry-After` asks, up to ten minutes, or 30 seconds (`production_jobs.run_after`).
- Every readable reply is kept in `agent_runs` with its messages, tokens and cost. If that record cannot be saved, the plan and its cost still are.
- The key is read only by the worker, from `services/worker/.env`.

## Consequences
- A price change at the host needs a change in `huggingface.py`. Until then the cap is slightly off.
- `agent_runs` holds playlist data, so it follows the same tenancy rules, and will need a retention rule.
- The library has no genre or mood per track, so the model judges by title and artist.

## Alternatives considered
- OpenRouter: similar, but needs another account.
- Letting the router pick the cheapest host: rejected because the price and the data policy would be unknown.
- Running the model locally: rejected because it needs far more memory than the development machine has.

## Revisit when
Another model or host is wanted, or tracks gain genre, mood or tempo.
