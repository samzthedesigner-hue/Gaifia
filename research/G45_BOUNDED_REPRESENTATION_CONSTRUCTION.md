# G45 — Bounded Representation Construction and Evaluation

**Status:** Implemented and regression-verified in G0-G53 run 53012135465 (392 tests passed).

## Purpose

G45 adds a mechanism for constructing an alternative feature representation
when individual supplied fields do not expose a useful relationship. It
compares the original feature view with a derived pairwise-relational view,
then evaluates both with the existing G41 concept-dimension learner.

## Construction mechanism

For each compatible pair of source fields, G45 constructs explicit relations:
- categorical equality;
- numeric less-than;
- numeric greater-than.

The derived feature specification is generated from the training schema and
applied unchanged to held-out observations. The representation learner does
not invent arbitrary executable code. It uses a small, auditable operator
grammar and explicit candidate, step, and derived-feature limits.

## Evaluation and selection

Each representation is passed to G41 using the same training and held-out
entity partitions. A representation is eligible only when its discovery run
completes and at least one candidate condition separates the training data
and generalizes exactly to held-out examples. Failed held-out hypotheses are
not eligible. The selector prefers the lowest-complexity eligible view; this
is a conservative preference for simpler representations, not a learned
utility function or proof that a representation is semantically optimal.

## Persistent proposal lifecycle

A completed selected representation can be written to the
PersistentCognitiveStore as a representation_candidate. The record stores
the derived feature definitions, candidate concept conditions, training and
held-out entity IDs/digests, and provenance. It explicitly marks promotion
and execution as unauthorized. Persistence is a reviewable proposal, not
automatic semantic-memory activation.

## Evidence boundary and limitations

G45 currently operates on caller-supplied labelled scalar feature records.
It does not parse raw language, discover source features from unstructured
episodes, learn causal relations, verify labels or dataset provenance, or
prove that examples are independent beyond enforcing disjoint entity IDs.
The derived representation family is limited to pairwise equality/order
relations. It does not yet handle temporal sequences, graphs, images, audio,
missing-value inference, higher-order relations, or open-ended representation
program synthesis.

A successful held-out result establishes only that the selected explicit
feature condition generalized to the supplied held-out cases. It is not
evidence of general intelligence or broad semantic understanding.

## Tests and CI

The G45 suite checks categorical and numeric relation construction, held-out
transfer, deterministic derivation, budget exhaustion, rejection of failed
representations, and persistence/reload of proposals without promotion.
The full regression workflow also runs the existing G19–G23 evidence
benchmarks and bounded G27 restart/resume experiment.
