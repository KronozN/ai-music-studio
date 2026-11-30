# ADR-0018: Frontend data layer

- Status: Accepted
- Date: 2026-11-30

## Context
Each page loaded data with its own useState, useEffect and cancellation flag, copied form state by hand, and turned every network failure into a generic error. There were no frontend tests.

## Decision
- Server state lives in TanStack Query. One QueryClient is provided from the (app) layout. Pages use typed hooks in lib/query/hooks.ts and never call useEffect to fetch.
- Forms use React Hook Form with a Zod schema that mirrors the API's validation. A schema and its payload mapper live beside the form in features/.
- request() has a 15 second timeout, reports an unreachable API as ApiError status 0, and reads Retry-After.
- Queries retry only transient failures (status 0, 429, 500, 502, 503, 504), twice at most, with jittered backoff that honours Retry-After. Mutations are never retried automatically, because creates have no idempotency key yet.
- Forms guard against double submission with a lock released only when the request settles.
- shadcn provides primitives (button, input, label, card, alert). The app is dark-only (class "dark" on html).
- Vitest with Testing Library covers client components and hooks. Async Server Components cannot be rendered in Vitest and are not unit tested.
- Pages migrate when they are next touched. New pages must follow this pattern.

## Consequences
- Pages still on the old pattern (music library, rights management, playlist detail, rights detail, user menu) coexist with migrated ones until touched.
- Adding idempotency keys to the API would allow retrying creates later.

## Alternatives considered
- Migrating every page at once: rejected as a large review with no UI tests behind it.
- A generated API client: deferred.

## Revisit when
The remaining pages are migrated, or the API gains idempotency keys.
