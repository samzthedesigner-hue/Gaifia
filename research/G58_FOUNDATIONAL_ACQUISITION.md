# G58 — Provenance-bound foundational acquisition

**Status:** Implemented; regression verification is being corrected. No broad training run was launched.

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
Tests cover chain acquisition and restart replay, branching acquisition, source provenance persistence, ID/group/split mismatch, target leakage, tampered manifests and budget exhaustion. CI initially exposed two real issues: G56 did not record the experience-to-group mapping needed to validate downstream annotations, and one G56 duplicate-content fixture was incorrect. Both have been corrected. The latest regression run is pending.

## Boundaries
- Raw text is not automatically parsed into facts; annotations must be reviewed and typed.
- This milestone demonstrates a source-bound structured acquisition route using existing relational learners. It does not establish broad subject competence, language understanding, or autonomous acquisition from arbitrary corpora.
- G59 must add independent foundational evaluation, including transfer, counterexamples, calibration and sealed test handling.
