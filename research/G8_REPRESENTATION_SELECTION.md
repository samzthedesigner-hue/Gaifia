# G8 — Evidence-driven representation-family selection

**Status:** Initial bounded prototype implemented and verified in GitHub Actions.  
**Date:** 2026-12-27

## Research question

Can Gaifia select a useful representation family from evidence, rather than assuming every target is a linear chain or every target is a connected graph?

## Implementation

G8 adds `gaifia/representation_induction.py`. It coordinates the existing G6 chain learner and G7 connected-graph learner:

1. Both learners receive the same background facts and positive/negative labels.
2. Both consume one shared candidate/step/time budget.
3. Each family reports its candidates and whether its search completed.
4. Only exact candidates (zero missed positives and zero covered negatives) are eligible.
5. Eligible candidates are ranked by an inspectable complexity proxy: body atom count, distinct variables, then a deterministic family tie-break.
6. A winner is selected only if **both** family searches complete. If either is incomplete, G8 returns no winner. A partially explored family cannot be mistaken for a losing representation.

Candidates remain proposals. G8 does not promote them into durable memory.

## Tests

- T127: chain evidence selects a chain representation.
- T128: triangle evidence rejects chain candidates and selects a connected-graph representation.
- T129: selected graph candidate transfers to disjoint held-out entity identifiers.
- T130: budget exhaustion prevents G8 from declaring a winner.

## Interpretation boundary

This is **representation-family selection**, not open-ended representation invention. The two candidate families and their grammars already exist in G6 and G7. G8 chooses between them; it does not invent new predicates, arbitrary data structures, latent dimensions, or unrestricted programs.

The complexity score is a small deterministic proxy, not a formal minimum-description-length proof. Exact fit to finite labels is not proof of truth. Synthetic transfer is not broad domain generalization.

## Known limitations and next research

- Only two predefined families are compared: linear chains and connected binary relational graphs.
- G7 remains fixed-body-length and variable-bounded.
- No learned intermediate relation invention, representation splitting/merging, or cross-episode persistent revision.
- No noisy labels, missing facts, causal discovery, natural-language teaching, or external dataset evaluation.
- Shared budgets may cause one family to consume most available resources; this is surfaced as incomplete rather than hidden.
- Next gate should test counterexample-directed representation revision and family expansion without using task names or hard-coded domain hints.

## Reproducibility

The tests are deterministic and use disjoint train/held-out entity identifiers while preserving the same semantic context. GitHub Actions run 52123860697 passed all 50 repository tests (G0–G8); the test step completed in 0.558 seconds. An earlier G8 transfer test failed because the fixture incorrectly changed the semantic context between train and held-out data. The fixture was corrected, and the complete regression suite then passed. The failure is retained in Actions history.
