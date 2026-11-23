# ADR-0011: Private evidence bucket with signed uploads

- Status: Accepted
- Date: 2026-11-23

## Context
Licence evidence (terms captures, receipts, correspondence) is sensitive and must be tamper-evident.

## Decision
- Store files in a private Supabase Storage bucket (license-evidence).
- The API issues short-lived signed upload URLs. It records SHA-256, size and MIME type, and enforces type and size limits server-side.
- Evidence rows are append-only: no delete endpoint.

## Consequences
- Files are never publicly addressable.
- Uploads bypass the API process, so large files do not tie it up.

## Alternatives considered
- Uploading through the API: rejected because of memory and timeout pressure.

## Revisit when
Retention or legal-hold requirements change.
