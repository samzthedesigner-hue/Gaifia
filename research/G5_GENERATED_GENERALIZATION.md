# G5 — Generated Generalization and Baseline Evaluation

**Status:** Experiment harness committed; CI verification pending.

## Research question

Does the bounded G3 rule learner acquire a relation-composition procedure from training examples and apply it to independently generated examples, rather than simply recalling entity pairs?

## Experimental design

- Three task families use distinct predicate names and entity types: kinship/person, routing/device, and geography/place.
- Four deterministic seeds are used per family (12 independent trials).
- Every trial creates three independently generated splits: training, validation, and final test.
- Entity identifiers are disjoint across all three splits.
- Each split has a guaranteed relation backbone plus seeded random forward edges, producing varied DAG shapes.
- A distractor relation is included.
- Positive labels are exactly the ordered entity pairs connected by a two-edge path. Every other ordered pair is explicitly negative.
- The learner receives only training background facts and training labels.
- The learned rule is evaluated on validation and final test facts without their labels being supplied to induction or candidate selection.

## Baselines

1. **Exact-example memorizer:** predicts only target pairs explicitly seen during training. Disjoint identifiers make this baseline's held-out recall zero by design.
2. **Hand-authored oracle rule:** the correct two-link composition is supplied explicitly. This is an upper-bound correctness baseline, not a fair learning competitor.
3. **Gaifia induced candidate:** selected from candidates that cover all training positives and no training negatives. The candidate is then frozen before validation/test evaluation.

Metrics: precision, recall and F1 on validation and final test. Search candidate and inference step consumption are checked against explicit budgets.

## Acceptance criteria

- All 12 independent trials complete within the declared search budgets.
- No entity identifier overlaps between train, validation, and test.
- The learner receives no validation or test facts or labels.
- The selected candidate achieves exact precision, recall and F1 on the generated held-out splits.
- Exact-example memorization has zero held-out recall.
- The oracle baseline also achieves exact held-out results.
- Results are reported as synthetic, grammar-specific evidence—not broad intelligence.

## Limitations and threats to validity

- The target concept is deliberately generated from a two-link relation composition, which is exactly the current hypothesis grammar. This validates learning within the known grammar, not discovery of arbitrary concepts.
- The oracle baseline is hand-authored and only confirms the task generator and inference engine.
- The memorization baseline is intentionally weak because test entity identifiers are disjoint.
- The benchmark does not yet test noisy labels, missing observations, changing causal mechanisms, cross-context ambiguity, longer compositions, recursion, or natural-language teaching.
- All splits share each family's relation schema and context, while entity identities and graph instances differ.
- The test harness is deterministic and synthetic; external datasets and human-created curricula are not involved.

## Reproducibility

Run the complete repository suite with:

`python -m unittest discover -s tests -v`

The G5 tests are in `tests/test_g5_generalization.py`. CI must pass against the commit containing this test before results are marked verified.
