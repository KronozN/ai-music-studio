# ADR-0009: TypeScript types generated from OpenAPI

- Status: Accepted
- Date: 2026-11-23

## Context
Hand-written types in apps/web/src/lib/api.ts duplicate the API schemas and can drift.

## Decision
- Generate TypeScript types from FastAPI's OpenAPI document into packages/shared-types.
- CI regenerates and fails on any diff.
- Zod is for form validation only, not for mirroring API types.

## Consequences
- An API change that breaks the frontend fails CI.
- A generation step must run after schema changes.

## Alternatives considered
- Manual types: rejected because of drift.

## Revisit when
The generator cannot express a schema the API needs.
