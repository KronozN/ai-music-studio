# ADR-0013: Private deployment with invite-only email and password sign-in

- Status: Accepted
- Date: 2026-11-23

## Context
The application holds licence evidence and approval powers. It is not a public product.

## Decision
- Public sign-ups are disabled in Supabase Auth. The owner creates users in the dashboard.
- Sign-in is email and password through a Server Action. Sessions are cookie-based via the Supabase SSR helpers.
- The Next.js proxy checks the session with getClaims() and redirects unauthenticated requests to /login. This is a convenience, not the security boundary: the API verifies the token itself (Step 1.4).
- Invitations and password resets are added when a second user is needed.

## Consequences
- No email-confirmation flow to build or test yet.
- Adding teammates later requires the invite flow and redirect URLs for the deployed domain.

## Alternatives considered
- Open sign-up with email confirmation: rejected because every new account would be a potential attacker with a workspace.
- OAuth providers: deferred until there is a reason for them.

## Revisit when
A second person needs access.
