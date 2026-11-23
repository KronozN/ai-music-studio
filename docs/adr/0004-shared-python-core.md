# ADR-0004: Shared ams_core package in a uv workspace

- Status: Accepted
- Date: 2026-11-23

## Context
The worker must re-run the same rights checks the API enforces, because a render request can wait in the queue while rights change.

## Decision
- services/core holds the package ams_core: enums and the rights checklist.
- The repository root is a uv workspace with members services/api and services/core (services/worker joins in Phase 3). One lockfile; requires-python is >=3.11 for every member.
- ams_core has no ORM or web imports. Rules read attributes only, so they work on database rows and test doubles.

## Consequences
- API and worker cannot disagree about what makes a track eligible.
- Dependency changes go through one lockfile.

## Alternatives considered
- Worker imports the API package: rejected because it couples the worker to the web layer.
- Copying the rules: rejected because copies drift.

## Revisit when
ams_core needs dependencies that conflict with a member's requirements.
