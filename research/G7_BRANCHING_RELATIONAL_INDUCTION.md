# G7 — Bounded Branching Relational Induction

**Status:** Implemented; verified in GitHub Actions run 33 (52123269224), commit `9e3ca1e2759712c972995681437bae61873e25c3`.

## Research question

Can Gaifia acquire a relational procedure whose body is not a linear chain, but a connected graph of simultaneous constraints with shared variables?

## Implementation

New module: `gaifia/branching_induction.py`.

- Enumerates canonical variable-partition patterns over binary body-atom argument slots.
- Enumerates ordered predicate assignments using observed binary predicate signatures.
- Enforces type consistency across every shared variable.
- Rejects disconnected body graphs.
- Permits shared variables to create branches, shared endpoints and cycles.
- Selects distinct typed head endpoint variables compatible with the target predicate.
- Scores candidates against positive and negative labels using the G1 inference engine.
- Shares candidate and inference budgets and returns explicit incomplete status on exhaustion.
- Keeps proposals separate from promotion; no automatic durable learning.

## Initial benchmark design

Two synthetic task families use a triangular condition:

1. Staffing: person has a skill; that skill is needed for a role; the person also has experience for that role.
2. Network: source has a route through a relay; the relay supports a destination; a direct link between source and destination is also required.

A target pair is positive only when all three relations are present. Training and held-out splits use disjoint entity identifiers. The intended induced body is a three-atom connected graph over three variables.

The G6 chain learner is included as a contrast: the triangle contains a third edge between the endpoints and cannot be expressed as a simple three-edge path under this curriculum.

## Tests

Four tests are added:

- Discover the triangular rule and transfer it to held-out entities in both task families.
- Confirm the G6 linear-chain learner cannot fit the triangular target in the staffing family.
- Check that every proposed candidate body is connected.
- Confirm explicit incomplete status under a zero-candidate budget.

## Verification and benchmark correction

The first G7 CI run exposed two useful benchmark defects: a direct relation alone could reproduce the positive labels, and the linear-chain comparison did not contain a chain-only counterexample. The curriculum was corrected by adding both a direct-only decoy and a chain-only decoy. The corrected full suite passed: **46 tests, including all four G7 tests**, in GitHub Actions run 33. The G6 linear-chain learner then failed to fit the triangle target as intended, while G7 transferred the three-variable conjunction to held-out entities in both families.

## Limits

- Fixed body length and bounded variable count; no unbounded graph synthesis.
- Only binary predicates and positive Horn conjunctions.
- No negation, inequality constraints, arithmetic, recursion, function symbols, or learned predicate invention.
- The candidate grammar is supplied by the implementation; the learner does not invent the general idea of graph structure.
- The benchmark is synthetic, small, deterministic and deliberately aligned with the implemented grammar.
- Candidate enumeration can grow combinatorially. No broad hardware scaling, peak-memory or natural-language learning claim is made.
- A perfect fit to the training labels is only a candidate proposal, not truth or automatic competence promotion.

G7 is a controlled expansion from linear-chain induction to connected relational graph-pattern induction—not general program induction or general intelligence.
