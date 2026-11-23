# ADR-0010: Frontend data and routing patterns

- Status: Accepted
- Date: 2026-11-23

## Context
The build runs with Cache Components enabled, so reading URL data (usePathname, useParams) outside a Suspense boundary fails the build.

## Decision
- Pages are server components that await params and pass plain props to client components.
- Layout-level code stays server-side. Hooks that read the URL live in small client components wrapped in Suspense (see SidebarNav).
- Dynamic routes have a loading.tsx.
- Adopt TanStack Query for server state, React Hook Form with Zod for forms, and shadcn/ui for components, migrating pages as they are touched.

## Consequences
- Fewer prerender surprises.
- Existing pages migrate gradually.

## Alternatives considered
- Disabling Cache Components: rejected because the constraint catches real problems early.

## Revisit when
Next.js changes the prerender rules.
