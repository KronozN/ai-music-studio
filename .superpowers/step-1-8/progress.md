Plan: docs/superpowers/plans/2026-11-29-step-1-8-frontend-data-layer.md
Ruling: treated "native" as approval of the plan and items A-E, since no changes were listed - cost if wrong: revert the Task 2 and Task 4 commits
Ruling: used branch feat/phase1-frontend-data-layer instead of a git worktree, since the repo is local and main is untouched - no cost
Task 0: complete (commit 325b795, typecheck passed)
Task 1: complete (commit 83b072b, tests: pnpm test:web → 2 passed)
Task 2: complete (commit a7a7536, tests: pnpm test:web → 3 files passed)
Task 2: Ruling: the 15 s timer also covers reading the response body - a stalled body would otherwise hang the page - cost if wrong: a slow but healthy download is cut at 15 s
Task 3: complete (commit 88589cd, tests: pnpm test:web → 4 files passed)
Task 3: Ruling: plain window check for server detection instead of TanStack's helper, since the helper's name changed between releases - cost: none
Task 4: complete (commit 926c055, tests: pnpm test:web → 5 files passed)
Task 5: complete (commit f30fe49, tests: pnpm test:web → 9 files passed)
Task 5: Ruling: added page tests that pin the old page's behaviour first, to cover Review Focus 2 (expired session) - cost: one extra test file
Task 5: Ruling: kept a native select for duration instead of the shadcn Select, since the extra dependency buys nothing yet - cost: none
Fix-up: root causes: hooks test misnamed hooks.tes.tsx so its 6 tests never ran (Task 3 was marked complete without them); lint rule react-hooks/refs rejected the ref read inside handleSubmit - moved the guard into the onSubmit event handler
Task 6: complete (commit 7786bc5, tests: pnpm test:web → 9 files, 54 tests passed)
Graphify batch H1-H5: complete (commit c73834d, tests: pnpm test:web passed)
