# G58 — Provenance-bound foundational acquisition

**Status:** Implemented and verified. GitHub Actions run 410 passed all 435 repository tests and every configured benchmark/session step, including the G59 sealed evaluation tests. No broad training run was launched.

## What it does
- Accepts reviewed, typed relational annotations anchored to exact G56 experience IDs.
- Requires a verified split manifest and verifies each experience ID maps to its declared source group and train/validation partition.
- Rejects train/validation ID leakage, group mismatch, and target-predicate leakage before writing cognitive state.
- Pins dataset ID, version, content fingerprint and split-manifest digest.
- Persists a separate source-evidence manifest containing source row IDs, group IDs, optional source locators and per-annotation digests. This preserves the audit link from a learned procedure back to the reviewed source material.
- Routes chain tasks through G31 and branching tasks through G32.
- Reuses the existing bounded induction, positive/negative validation, entity-disjoint held-out checks, persistent promotion and post-restart replay.
- Supports domain tags from G25; the current learning representation is relational, not a general natural-language learner.

## Tests
Tests cover chain acquisition and restart replay, branching acquisition, source provenance persistence, ID/group/split mismatch, target leakage, tampered manifests and budget exhaustion. CI initially exposed several integration/test-fixture issues. G56 now records the experience-to-group mapping; the duplicate-content, split-tampering and target-label checks were corrected. The full regression and configured benchmarks now pass.

## Boundaries
- Raw text is not automatically parsed into facts; annotations must be reviewed and typed.
- This milestone demonstrates a source-bound structured acquisition route using existing relational learners. It does not establish broad subject competence, language understanding, or autonomous acquisition from arbitrary corpora.
- G59 must add independent foundational evaluation, including transfer, counterexamples, calibration and sealed test handling.
