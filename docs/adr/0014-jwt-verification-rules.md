# ADR-0014: JWT verification rules

- Status: Accepted
- Date: 2026-11-24

## Context
ADR-0007 puts authorisation in the API. This ADR records the exact rules for accepting a token.

## Decision
- Keys come from the issuer's published key set, at <issuer>/.well-known/jwks.json. The URL is derived from configuration and never from the token.
- PyJWKClient is created once at startup with a bounded cache (about 300 s), a refetch cooldown (about 30 s), jitter, and a 5 s timeout.
- Only ES256 and RS256 are accepted. The allow-list lives in code. The shared-secret algorithm and unsigned tokens are rejected.
- Required claims: exp, iat, sub, iss, aud. Issuer and audience must match. Clock leeway is 30 s.
- Only role "authenticated" is accepted, and anonymous users are rejected.
- Any token problem returns 401 with a generic body and a WWW-Authenticate header. Unreachable keys return 503. Reasons are logged server-side without token contents.
- A personal workspace is created lazily on the first GET /me. A unique constraint on personal_owner_id makes concurrent first requests safe.
- The API refuses to start without SUPABASE_JWT_ISSUER. There is no switch that disables authentication.

## Consequences
- Tokens issued before the project's keys were rotated to asymmetric signing are rejected until the user signs in again.
- A Supabase outage does not break requests whose keys are already cached.

## Alternatives considered
- Calling Supabase to validate every token: rejected for latency and availability coupling.
- Accepting the legacy shared secret: rejected, because anyone holding it can mint tokens.

## Revisit when
We need several issuers, single sign-on, or to require multi-factor assurance (the aal claim) for approvals.
