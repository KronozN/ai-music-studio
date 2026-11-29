Design: Step 1.8 frontend data layer

Problem. Every page loads data with its own useState, useEffect and cancelled flag, and form state is mirrored by hand. request() turns network failures into a generic "Request failed" with status 500. There are no frontend tests.

Evidence (Graphify, commit a0f2330, index about 16 hours old). Verified: request() api.ts L135, ApiError L6, authHeaders() L129, api L175, the useEffect pattern in dashboard/page.tsx L6, and useActionState in the login form. Not verified: whether Step 1.7's alias block is in your HEAD, which Task 0 checks.

Chosen scope: option 1. Foundation plus two pilot pages (Dashboard and Playlists), with tests. Other pages keep working unchanged because the api object's interface doesn't change.

Omniout. The skill is scoped to LLM API calls, and this step has none, so I'm not applying it as written. I'm borrowing its rules for our own API calls: a timeout on every call, retry only transient failures (network, 429, 5xx) with jittered backoff and honouring Retry-After, and no retry on 4xx. Its real use comes in Phase 4, when we build the LLM provider adapter and simulate 429, 5xx and timeouts.

Success. The two pilot pages use the new pattern and their tests pass. pnpm typecheck, pnpm lint, pnpm test:web and pnpm build are green. Every other page behaves exactly as before.