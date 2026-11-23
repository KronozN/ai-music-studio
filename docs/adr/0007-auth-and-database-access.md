# ADR-0007: API-mediated data access with RLS deny-by-default

- Status: Accepted
- Date: 2026-11-23

## Context
The browser should not read tables directly. Supabase exposes a public key, so tables must be safe even if that key is used directly.

## Decision
- Supabase Auth handles sign-in. FastAPI verifies the JWT (signature, issuer, audience, expiry) with a maintained library, using asymmetric signing keys published at the JWKS endpoint. The legacy shared secret is not used.
- Authorisation (ownership and roles) is enforced in the API.
- RLS is enabled on every table with no policies, so direct access is denied. Policies are added only if the frontend later reads Supabase directly.

## Consequences
- Two-user negative tests run at both API and RLS level.
- The service-role key stays on the server.

## Alternatives considered
- Frontend talking to Supabase directly: rejected because rights rules must be enforced in one place.

## Revisit when
Realtime subscriptions are needed in the browser.
