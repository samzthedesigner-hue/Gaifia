# G46 — Sealed final evaluation for constructed representations

**Status:** Implemented and regression-verified in G0-G53 run 53012135465 (392 tests passed).

## Motivation

G45 constructs candidate feature representations and selects among them using a disjoint held-out partition. Once that partition influences representation or hypothesis selection, it is validation evidence; it must not also be presented as an untouched final test. Repeatedly choosing among candidates against the same "held-out" set leaks evaluation information into selection.

## Mechanism

G46 introduces a three-way protocol:

1. **Training partition:** G45 derives pairwise relational features and fits candidate conditions.
2. **Validation partition:** G45 compares the original and constructed representations and selects one representation. A single deterministic validated condition is frozen before final-test labels are read.
3. **Sealed final-test partition:** the frozen condition is applied once; false positives, false negatives, correct count, total, accuracy and partition digests are reported. Final-test outcomes never trigger reselection.

All three partitions require positive and negative examples, consistent typed feature schemas, unique entity IDs and globally disjoint identities. The final-test data are not passed to the G45 constructor.

## Evidence and limits

- This is an evaluation-integrity improvement, not a new learning algorithm.
- Split identity checks and digests do not prove provenance, independence, representativeness, absence of duplicate underlying entities, or absence of upstream contamination. The data provider must attest to those properties.
- G45 still works on caller-supplied structured scalar features; G46 does not parse raw language or discover semantic features from unstructured experience.
- The selected condition is deterministic and frozen before final-test evaluation. A failed final test is reported as a failure; it is not repaired by trying another candidate on the same test set.
- No concept or representation is automatically promoted into active memory.

## Verification

The G46 regression tests cover successful three-way evaluation, final-test failure reporting without reselection, cross-partition identity overlap, unbalanced test partitions, and validation failure. The full repository CI result is the authoritative verification record.
