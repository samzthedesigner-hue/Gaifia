# G39 — Evidence-Gated Memory Consolidation

Date: 2026-12-28
Status: Implemented; CI verification pending.

## Capability

G39 scans durable cognitive episodes and groups only completed executions by a
canonical operation-graph shape. Concrete input digests are deliberately
excluded so the candidate describes a workflow shape rather than memorizing
particular input values.

A candidate requires at least three distinct task identities by default.
Repeated records for the same task do not count as independent evidence.
Failed, deferred, blocked, clarification and abstained episodes are excluded.

## Conflict handling

Observed output-kind signatures are grouped. If the same workflow shape has
multiple output-kind signatures, the candidate is marked disputed rather than
silently averaging or selecting one. This is a conservative first conflict
signal, not a complete semantic contradiction detector.

## Safety

Consolidation produces a reviewable `consolidation_candidate` record only.
It cannot promote a procedure, alter existing knowledge, execute a workflow,
or authorize external actions. Each candidate depends on its supporting
episodes. Repeated consolidation appends review records rather than rewriting
history.

## Limits

This is not autonomous concept formation or general semantic memory. The
current signal is repeated operation-graph shape plus coarse output-kind
consistency. It does not establish that a workflow generalizes to new tasks.
A separate held-out validation and promotion protocol is required before a
candidate can become reusable procedural knowledge.

## Tests

Single-episode rejection; independent episode threshold; input-value
invariance; conflicting output kinds; exclusion of failed/deferred episodes;
duplicate task identity; task-family filtering; append-only reconsolidation;
configuration limits.
