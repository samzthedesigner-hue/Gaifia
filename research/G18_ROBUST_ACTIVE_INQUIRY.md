# G18 — Robust inquiry with missing evidence and held-out adequacy audit

**Status:** Implemented; full repository regression passed in GitHub Actions run 52144559600: 102 tests, 0 failures (3.607 seconds).

## Research question

Can the G13 disagreement selector avoid treating missing evidence as a negative answer, and can Gaifia refuse to endorse a unique candidate that fails an independent audit?

## Implementation

Added `gaifia/robust_inquiry.py` with:
- Explicit three-valued oracle responses: `True`, `False`, or `None`.
- Missing answers are recorded but never used to eliminate hypotheses.
- Query selection continues over unasked items, using only hypotheses and revealed non-missing labels.
- A separate audit-label mapping is withheld from query selection and used only after inquiry ends.
- A unique surviving hypothesis is merely a candidate. It becomes selected only if a non-empty independent audit meets the declared accuracy threshold.
- Candidate-budget exhaustion returns an incomplete result and never selects a winner.
- Deterministic query ordering and bounded query count.

## Verification

- Initial G18 run 52144456349 failed: a unique candidate was returned despite a failed audit. This exposed a real false-certainty defect.
- Corrected the lifecycle so audit failure leaves `selected_hypothesis=None`.
- Final full regression: run 52144559600 — **102 tests passed, 0 failures**.

## What this establishes

The prototype distinguishes a unique survivor under revealed evidence from a candidate that independently passes an audit. Missing responses are not silently converted to negative labels, and an audited failure blocks selection.

## Limitations

This is not yet a full noisy-learning or distribution-shift benchmark:
- Noise and shift are supplied as fixed response/audit maps; this gate does not generate or sweep noise rates.
- It does not model repeated queries with contradictory repeated answers; each query is asked at most once.
- The audit set is an externally supplied finite set, not a calibrated statistical confidence interval or proof of open-world adequacy.
- No paired multi-world statistical comparison against random selection has yet been run.
- The disagreement selector still assumes a supplied finite hypothesis set. A wrong candidate set can be rejected only when the audit exposes the mismatch.
- No natural-language question generation or autonomous scientific discovery.

G18 is a narrow safety/uncertainty improvement, **not** evidence that active inquiry is robust in general. Next: seeded multi-world generation, controlled noise/missingness/shift sweeps, random and information-gain baselines, and paired metrics with final test labels isolated from selection.
