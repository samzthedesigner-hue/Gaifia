# G19 — Paired multi-world active-inquiry comparison

**Status:** Implementation committed; CI result pending at time of this report draft.

## Research question

Does hypothesis-disagreement inquiry remain useful across independently generated finite worlds, rather than only on the single hand-constructed G13 example?

## Benchmark design

```gaifia/multiworld_inquiry.py``` generates seeded synthetic worlds. Each world contains:
- A generated target concept and a finite set of competing candidate hypotheses.
- A training query partition whose labels are revealed only after each query is selected.
- A disjoint audit partition that is withheld from selection and checked only after inquiry ends.
- Paired runs of disagreement and seeded random selection using the same world and query budget.

The benchmark records query count, whether a candidate was selected, audit accuracy, exact audit adequacy and number of surviving hypotheses. It returns per-world results and per-strategy summaries. Seeds and configuration are explicit and deterministic.

## Leakage boundary

The selector receives only the training query pool and its response mapping. Audit queries and labels are passed separately to the post-inquiry audit. The target hypothesis is present in the finite candidate set by construction; therefore this benchmark tests query selection among candidate hypotheses, not open-world hypothesis invention.

## Interpretation limits

- Synthetic finite binary-label worlds only.
- Clean oracle responses in this gate; no noise, missing answers, contradictory repeats or distribution-shift sweep yet.
- Candidate set contains the target; misspecification is not the focus of G19.
- Exact audit adequacy is measured on a finite held-out set, not a statistical confidence guarantee.
- Disagreement's pairwise split score is equivalent to a balanced partition objective under equal candidate weighting; no separately calibrated probabilistic information-gain claim is made.
- Random and disagreement are paired on identical worlds and budgets. No claim of superiority should be made until actual aggregate results are collected and reviewed.

## Pass/fail discipline

The test suite verifies paired world coverage, deterministic reproducibility, query/audit partition boundaries and invalid configuration rejection. CI success verifies implementation integrity, not a scientific performance win. Report measured strategy summaries separately; if disagreement does not consistently beat random, preserve that result and investigate rather than tuning seeds to force a win.

## Next gate

G20 should add controlled response noise and missingness rates, repeated contradictory observations, and candidate-set misspecification. It should preserve paired seeds, equal budgets, and a final untouched audit partition.
