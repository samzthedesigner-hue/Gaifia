# G38 — Persistent Cognitive Workspace

Date: 2026-12-28
Status: Implemented and regression-verified in G0-G53 run 53012135465: 392 tests passed, with G19-G23 benchmarks and the G27 restart/resume experiment successful.

## Why this exists

G37 records completed or attempted task episodes, but it does not maintain a
live workspace while a task is underway. G38 adds a bounded, append-only
working-memory layer on the same persistent cognitive store.

## Workspace contents

- One top-level task goal.
- Explicit subgoals with dependencies and lifecycle states.
- Assumptions with evidence references, confidence and a challenged flag.
- Typed intermediate results with their producing operation and evidence refs.
- Unresolved questions.
- Revision number and active/closed lifecycle.

## Integrity and control

Each update is a new immutable cognitive record that depends on the previous
revision. A stale writer cannot overwrite a newer revision. Goal dependencies
must reference existing subgoals and be acyclic. Item counts are bounded.
Intermediate values must have deterministic serializable representations.
A workspace cannot close while questions or challenged assumptions remain,
or while any goal is pending, active or blocked. Closed workspaces are immutable.

## Deliberate limits

G38 is a storage and validation substrate, not a planner. It does not decide
what goals to create, infer assumptions, establish truth, or choose operations.
The caller supplies updates. Evidence references are identifiers, not proof.
It does not consolidate episodes into semantic knowledge or automatically
forget records. Those require independent validation and conflict/retraction
policies and remain future work.

## Acceptance tests

Persistence and reopen, revision ordering, stale update rejection, dependency
validation and cycle rejection, challenged assumption and open-question
closure gates, closed-workspace immutability, item budget and task isolation.
