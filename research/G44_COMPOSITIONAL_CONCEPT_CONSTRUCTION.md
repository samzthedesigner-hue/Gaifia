# G44 — Compositional Concept Construction

**Status:** Implemented and regression-verified in G0-G53 run 53012135465 (392 tests passed).

## Purpose
G44 extends G41's one-condition concept-dimension discovery by constructing
bounded conjunctions of typed conditions. A candidate can therefore express a
concept whose supplied examples require more than one feature dimension.

## Mechanism
- Reuses G41's typed condition generation and partition validation.
- Enumerates canonical conjunctions up to a caller-selected term limit.
- Uses explicit step and candidate budgets.
- Requires exact separation on the training partition and an entity-disjoint
  held-out partition.
- Preserves held-out false positives and false negatives for rejected
  hypotheses.
- Suppresses supersets of an already accepted conjunction as redundant.
- Reports budget or output truncation as incomplete, never as a completed
  negative search.

## Evidence boundary
G44 operates on caller-supplied scalar feature observations and labels. It
does not extract features from raw language, discover the meaning of feature
names, infer causal relationships, establish that a label is correct, or
independently verify partition provenance. Held-out entity separation is
enforced structurally, but the caller remains responsible for provenance,
representativeness and label quality.

A successful result is a proposal only. G44 does not write semantic memory,
promote procedures, change G39 consolidation state, or authorize execution.

## Relationship to prior milestones
- G41 discovers single-feature conditions.
- G42 aligns supplied relational rule structures across domains.
- G43 tests projection of an aligned relational rule on supplied target cases.
- G44 composes multiple typed feature conditions and tests generalization.

These are complementary bounded mechanisms, not a unified raw-experience
concept learner. The next integration challenge is to acquire and validate
useful representations from less-structured episodes, then compare competing
representation families under independent transfer tests.

## Tests
The G44 suite covers multi-condition discovery, held-out rejection, disjoint
partitions, deterministic output, budget exhaustion and explicit truncation.
