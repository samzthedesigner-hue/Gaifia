# G39 — Evidence-Gated Memory Consolidation

Date: 2026-12-28
Status: Implemented and regression-verified in G0-G53 run 53012135465: 392 tests passed, with G19-G23 benchmarks and the G27 restart/resume experiment successful.

## Capability

G39 scans durable cognitive episodes and groups only internally consistent,
completed executions by a canonical operation-graph shape. Concrete input
digests and provenance values are excluded. Operation order, operation IDs,
named input slots, typed input kinds, dependency edges and output kinds remain
part of the representation. Concrete node IDs are normalized to graph-order
positions so independently instantiated graphs can match.

The episode trace must have exactly one row per graph node, in graph order,
and each row's node ID, operation ID and completion status must agree with the
stored graph. Output records must correspond exactly to graph nodes. Malformed
or partial episodes are excluded.

Task family is part of the pattern digest. Identical mechanics from different
domains are not silently merged into one procedure candidate.

A candidate requires at least three distinct task identities by default.
Repeated records for the same task do not count as independent evidence.
Failed, deferred, blocked, clarification and abstained episodes are excluded.

## Conflict handling

Observed output-kind signatures are grouped in graph order rather than by
concrete node ID. If the same canonical workflow shape has multiple output-kind
signatures, the candidate is marked disputed rather than silently averaging
or selecting one. This is a conservative type-level conflict signal, not a
complete semantic contradiction detector.

## Safety

Consolidation produces a reviewable `consolidation_candidate` record only.
It cannot promote a procedure, alter existing knowledge, execute a workflow,
or authorize external actions. Each candidate depends on its supporting
episodes. Repeated consolidation appends review records rather than rewriting
history.

## Limits

This is not autonomous concept formation or general semantic memory. The
current signal is repeated typed operation-graph shape plus output-kind
consistency. It does not establish that a workflow generalizes to new tasks.
Distinct task IDs do not prove statistically independent data sources or
independent environments. A separate held-out validation and promotion
protocol is required before a candidate can become reusable procedural
knowledge.

## Verification added in v2

- Distinct local node IDs and output data do not prevent structurally identical
  episodes from matching.
- Trace rows must match the actual graph node IDs and operation IDs.
- Task families are separated during grouping.
- Output-kind comparison is normalized by graph order after grouping, so mismatches become disputed evidence.
- Existing single-success, independence threshold, conflict, failure/defer,
  duplicate-task, filtering, append-only review and limit tests remain.


The G39 regression suite now also exercises consolidation on actual G37
controller-generated episode records (not only hand-built fixture payloads)
and verifies that different operation versions do not collapse into one
procedure pattern.
