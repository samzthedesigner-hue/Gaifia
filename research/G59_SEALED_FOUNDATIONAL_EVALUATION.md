# G59 — Sealed foundational evaluation

**Status:** Implemented and verified. GitHub Actions run 410 passed all 435 repository tests and every configured benchmark/session step.

## Implemented
- Evaluates active G31/G32 procedures against evidence anchored only to G56's held-out test IDs.
- Requires the exact dataset ID, pinned version, split digest and G58 source-evidence manifest to match.
- Verifies each test experience ID is bound to its source group and that the group belongs to the test partition.
- Rejects training/validation ID reuse, training/validation entity overlap, target-predicate leakage in facts, duplicate or contradictory labels, and invalid test partitions.
- Executes through the registered relational procedure adapter under an explicit resource budget.
- Reports TP/FP/TN/FN, accuracy, precision, recall, specificity, false-positive rate and an always-negative baseline.
- Reports only cases actually completed if the evaluation budget is exhausted.
- Does not mutate the cognitive store or promote/retract a procedure.
- Generates a deterministic report digest and supports configurable acceptance thresholds.

## Important limitation
G31/G32 currently produce deterministic binary derivations, not calibrated probability estimates. G59 explicitly reports calibration as `not_estimable_deterministic_binary_adapter`; therefore a passing G59 accuracy report alone does **not** satisfy the complete D0 stage gate, which still requires a valid calibration measure and other evidence. No calibration claim is made.

## Tests added
Covers a passing sealed test, zero memory mutation, train/validation leakage, entity leakage, weak-performance rejection, tampered split/source rejection and invalid thresholds.

## Next
G60 develops guided competence from demonstrations and structured instructions. G61 adds task/dialogue evaluation. D0 remains incomplete until its full stage gate is evidenced.
