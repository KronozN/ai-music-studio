# ADR-0017: Frontend API types are generated from the backend

- Status: Accepted
- Date: 2026-11-26

## Context
apps/web/src/lib/api.ts held hand-written copies of the API schemas. They drifted and had to be edited by hand in nearly every step.

## Decision
- The API's OpenAPI document is exported to packages/shared-types/openapi.json, and openapi-typescript generates src/schema.d.ts from it. Both are committed.
- api.ts re-exports the generated types under the names the pages already use, so pages never import generated names directly.
- A pytest test and a CI job both fail when the committed files differ from what the backend produces.
- Response bodies in the OpenAPI schema must be fully typed. Untyped dictionaries are not used for structures the frontend reads.

## Consequences
- Changing a Pydantic schema means running `pnpm types:generate` and committing the result.
- The types describe the contract. They do not validate responses at runtime.
- Renaming a backend schema class changes a generated name, and the aliases in api.ts must follow.

## Alternatives considered
- Generating a full client (openapi-fetch or similar): deferred until the TanStack Query step.
- Hand-maintained types plus review discipline: rejected because it has already failed.

## Revisit when
The frontend adopts a generated client, or a second consumer of the API appears.
