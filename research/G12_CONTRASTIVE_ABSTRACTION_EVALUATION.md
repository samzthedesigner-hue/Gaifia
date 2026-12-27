# G12 — Contrastive evaluation of relational abstractions

**Status:** Implemented and verified in GitHub Actions run 52127132010 (commit `2ff6725dec086f8d709464ae5b19c1425323c1bf`); all 68 repository tests passed, including five G12 tests. The regression test step completed in 2.024 seconds.

## Research question

Can Gaifia distinguish a useful recurring relational abstraction from a frequent but irrelevant pattern?

## Method

G12 reuses G11's observation-first typed two-edge motif proposals. Each proposal is executed against the same observations using the existing bounded inference engine. Its predicted endpoint pairs are compared with explicit positive and negative contrastive labels.

For each candidate, G12 records true positives, false positives, false negatives, precision, recall and F1. A candidate is eligible only if it has at least one true positive and meets caller-specified precision and recall thresholds. The selected proposal maximizes F1 with deterministic tie-breaks. Discovery and inference share one resource budget.

## Tests

1. A lower-frequency useful motif beats a more frequent distractor under contrastive labels; a support-only ranking selects the distractor.
2. A later negative counterexample changes the candidate's score and makes it ineligible.
3. Contradictory positive/negative labels for the same contextual pair are rejected.
4. Budget exhaustion returns no partial scores or winner.
5. A frequent candidate without positive evidence is never selected.

## Boundaries and limitations

- The hypothesis space remains G11's two-edge typed directed paths.
- Contrastive labels are supplied externally; Gaifia does not yet autonomously decide which observations matter or acquire labels through inquiry.
- Pair labels are contextual endpoint pairs; this is not causal discovery or a proof that the motif is a real-world concept.
- Evaluation uses the same observed facts for candidate execution; independent held-out evidence and noisy-label experiments remain necessary.
- F1 and thresholds are transparent selection criteria, not universal measures of meaning or usefulness.
- Candidate proposals remain ephemeral and are never automatically promoted into durable competence.
- No persistence, provenance-linked transactions, all-support proofs, or safe retraction yet.

## Interpretation

Passing the tests would establish a narrow but important distinction: frequency can nominate a candidate, while contrastive predictive evidence can reject a frequent distractor and revise a previously acceptable proposal after a counterexample. It would not establish open-ended concept discovery or general intelligence.
