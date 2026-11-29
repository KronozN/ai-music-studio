Step 1.8 Frontend Data Layer Implementation Plan

For agentic workers: REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (- [ ]) syntax for tracking.

Goal: Adopt TanStack Query, React Hook Form with Zod, shadcn primitives and Vitest, proven on the Dashboard and Playlists pages.

Architecture: One QueryClient provider in the (app) layout. Typed hooks wrap the existing api object. Forms are RHF with a Zod schema. request() gains a timeout and distinguishes network failures, and the query client applies a retry policy built on that.

Tech Stack: Next.js 16, React 19, TypeScript, @tanstack/react-query, react-hook-form, @hookform/resolvers, zod, shadcn (Tailwind v4), Vitest with Testing Library.

Spec: docs/superpowers/specs/2026-11-29-step-1-8-frontend-data-layer-design.md

Global Constraints
The api object's method names and signatures, and the type aliases from Step 1.7, do not change. Only the pilot pages and shared layers change.
Mutations never auto-retry. There is no idempotency key on creates yet, so a retry could duplicate a playlist.
Cache Components is on: do not add useSearchParams or usePathname to the pilot pages.
No localStorage. No new global CSS beyond what shadcn's init writes.
Vitest can't render async Server Components, so we test only client components and hooks (Next.js notes this limitation). 
nextjs
Review Focus
Double submit: a second click on Create while pending must not call the API twice (Task 5 test).
Expired session: a 401 must not be retried, and the page must show an error rather than spin forever (Tasks 2, 3, 5).
API down: retries are bounded and the message is "Cannot reach the API" (Task 2).
Stale list after create: the list is invalidated and refetched (Task 3).
Genre input: trailing commas, blanks, case-insensitive duplicates, and more than 8 genres (Task 5 schema tests).
Task 0: Preflight and docs
[ ] git switch main && git pull && git switch -c feat/phase1-frontend-data-layer
[ ] Run git rev-parse --short HEAD and grep -n "shared-types" apps/web/src/lib/api.ts. Gate: if the grep prints nothing, stop and finish Step 1.7 Part D first.
[ ] Run pnpm typecheck. It must pass before any change.
[ ] Save this spec and plan under docs/superpowers/specs/ and docs/superpowers/plans/. Commit: docs: add step 1.8 spec and plan.
Task 1: Test harness

Files: create apps/web/vitest.config.mts, apps/web/src/test/setup.ts, apps/web/src/components/status-badge.test.tsx. Modify apps/web/package.json and the root package.json.

[ ] Install: pnpm --filter web add -D vitest @vitejs/plugin-react jsdom @testing-library/react @testing-library/dom @testing-library/user-event @testing-library/jest-dom vite-tsconfig-paths. This is the package set from the Next.js Vitest guide plus user-event and jest-dom. 
nextjs
[ ] Config: plugins tsconfigPaths() and react(), environment: "jsdom", setupFiles: ["./src/test/setup.ts"] (which imports @testing-library/jest-dom/vitest). Scripts: "test": "vitest run" in the web app and "test:web": "pnpm --filter web test" at the root.
[ ] Failing test first: render StatusBadge status="PENDING_REVIEW" and expect the text "PENDING REVIEW". Run pnpm test:web.
[ ] Make it pass (config only, since the component already exists). Commit: test(web): add Vitest and Testing Library.
Task 2: Harden request() and the retry policy

Files: modify apps/web/src/lib/api.ts (ApiError L6, request L135). Create apps/web/src/lib/retry.ts. Tests: apps/web/src/lib/api.test.ts, apps/web/src/lib/retry.test.ts.

Interfaces:

ts
// api.ts: ApiError gains retryAfterMs?: number. status 0 means network failure or timeout.
// retry.ts
export function shouldRetry(failureCount: number, error: unknown): boolean;
export function retryDelay(failureCount: number, error: unknown): number;
[ ] Failing tests for request() (mock fetch, and mock @/lib/supabase/client to return a fixed token):
a rejected fetch throws ApiError with status 0 and a message containing "Cannot reach the API";
a fetch that never resolves times out (fake timers, 15 s) with status 0 and "timed out";
a 409 keeps its blockers list;
a 429 with Retry-After: 2 sets retryAfterMs to 2000.
[ ] Failing tests for shouldRetry, as a table. Retry status 0, 429, 500, 502, 503, 504 up to 2 times. Never retry 400, 401, 403, 404, 409, 422. For retryDelay: exponential from 500 ms with ±20% jitter, capped at 8 s, and retryAfterMs wins when present (capped at 30 s).
[ ] Implement with a manual AbortController and setTimeout, which works in every environment. Run the tests, then pnpm test:web && pnpm typecheck. Commit: feat(web): request timeout, network error status and retry policy.
Task 3: Query layer

Files: create apps/web/src/lib/query/client.ts, apps/web/src/lib/query/keys.ts, apps/web/src/lib/query/hooks.ts, apps/web/src/components/providers.tsx, apps/web/src/lib/query/hooks.test.tsx. Modify apps/web/src/app/(app)/layout.tsx.

[ ] Install pnpm --filter web add @tanstack/react-query.
[ ] Interfaces:
ts
export function makeQueryClient(): QueryClient;   // queries: staleTime 30_000, retry: shouldRetry, retryDelay; mutations: retry false
export const queryKeys: { playlists: readonly ["playlists"]; health: readonly ["health"] };
export function usePlaylists(): UseQueryResult<Playlist[], ApiError>;
export function useCreatePlaylist(): UseMutationResult<Playlist, ApiError, PlaylistCreate>; // invalidates queryKeys.playlists
export function useApiHealth(): UseQueryResult<{ status: string }, ApiError>;               // retry: false
[ ] Providers is a client component. Next.js's guide says to wrap routes that use TanStack Query in a provider, create a new client per server render, reuse one in the browser, and place the provider in the nearest shared layout. It goes in (app)/layout.tsx only, so the sign-in route is untouched. Use the server check that the installed version documents (isServer or environmentManager.isServer()). 
nextjs
[ ] Failing tests (mock @/lib/api, keeping the real ApiError; wrap in a fresh QueryClient with retry: false):
usePlaylists returns the API's data;
it exposes an ApiError on failure;
useCreatePlaylist success triggers a second listPlaylists call;
makeQueryClient().getDefaultOptions().mutations?.retry is false.
[ ] Implement, then run the tests. Commit: feat(web): TanStack Query provider and playlist hooks.
Task 4: shadcn foundation (major change)

Files: the CLI creates apps/web/components.json, apps/web/src/lib/utils.ts and apps/web/src/components/ui/*, and edits apps/web/src/app/globals.css. Modify apps/web/src/app/layout.tsx. Test: apps/web/src/lib/utils.test.ts.

[ ] From apps/web: pnpm dlx shadcn@latest init. The CLI checks the framework, validates Tailwind v4 and the import alias, writes components.json, updates the CSS variables and creates lib/utils.ts. Choose Neutral, accept the defaults, and read git diff on globals.css and package.json before continuing. Note which primitive library it installs. 
vercel
[ ] pnpm dlx shadcn@latest add button input label card alert. Nothing else: no shadcn form component (RHF is used directly) and no table.
[ ] Set <html lang="en" className="dark"> so shadcn's variables match the existing dark UI.
[ ] Failing test first for cn: cn("p-2", "p-4") returns "p-4", and falsy values are dropped. Make it pass. Run pnpm build and look at a hand-styled page, which should be unchanged. Commit: feat(web): add shadcn base and the cn helper.
Task 5: Playlists page, forms and schema

Files: create apps/web/src/features/playlists/schema.ts, apps/web/src/features/playlists/playlist-form.tsx, apps/web/src/features/playlists/schema.test.ts, apps/web/src/features/playlists/playlist-form.test.tsx. Modify apps/web/src/app/(app)/playlists/page.tsx.

[ ] Install pnpm --filter web add react-hook-form @hookform/resolvers zod. The resolvers' README documents zodResolver with Zod 4 and shows it inferring the output type. Confirm with pnpm why @hookform/resolvers that you have a current release (I believe 5.1 or later is needed for Zod 4, medium confidence). 
githubusercontent
[ ] Interfaces:
ts
export const playlistFormSchema: z.ZodType<PlaylistFormValues>; // name 2-120 trimmed, genres text, durationMinutes "30" | "45" | "60"
export function parseGenres(text: string): string[];            // split on commas, trim, drop blanks, dedupe case-insensitively
export function toPlaylistCreate(values: PlaylistFormValues): PlaylistCreate;
export function PlaylistForm(): JSX.Element;                    // uses useCreatePlaylist
[ ] Failing schema tests: a one-character name is rejected; "Lo-fi, lo-fi, ,Ambient" becomes two genres; nine genres or only commas is rejected with "Enter between 1 and 8 genres"; toPlaylistCreate returns the expected payload (target_duration_minutes: 45).
[ ] Failing form tests (mock @/lib/api, use user-event): invalid input shows messages and makes no API call; valid submit calls createPlaylist once with the right payload and clears the name; two quick clicks produce one call; a 422 ApiError message appears in role="alert"; the button is disabled while pending.
[ ] Implement. The page uses usePlaylists for the list, keeping the existing "Loading…", "No playlists yet." and error states and the link to /playlists/[id]. Run pnpm test:web && pnpm typecheck && pnpm lint. Commit: feat(web): playlists page on TanStack Query and React Hook Form.
Task 6: Dashboard page

Files: modify apps/web/src/app/(app)/dashboard/page.tsx. Test: apps/web/src/app/(app)/dashboard/dashboard.test.tsx.

[ ] Failing tests (mocked hooks or API): shows "–" while loading, the playlist count once loaded, and "Unreachable" when health fails.
[ ] Replace the useEffect blocks with usePlaylists and useApiHealth. Run the tests. Commit: feat(web): dashboard on TanStack Query.
Task 7: CI, docs, ADR

Files: modify .github/workflows/ci.yml. Create docs/adr/0018-frontend-data-layer.md. Modify README.md.

[ ] Add pnpm --filter web test to the web job after typecheck.
[ ] ADR-0018 records the pattern: server state in TanStack Query, forms in RHF with Zod, retry policy, mutations never retried, "pages migrate when they are next touched, and new pages must use the pattern".
[ ] Final checks: pnpm typecheck && pnpm lint && pnpm test:web && pnpm build, then a browser smoke test of every page (the unmigrated ones should behave exactly as before). Commit, push, open the pull request, and wait for all CI jobs to pass.

Self-review: every Review Focus item maps to a test, the api interface is untouched, and each task ends in a green, committable state.