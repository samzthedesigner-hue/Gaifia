# G19 — Paired multi-world active-inquiry comparison

**Status:** Implemented and verified. GitHub Actions run [52145075925](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52145075925) passed 106 tests and completed the paired 30-world benchmark.

## Research question

Does hypothesis-disagreement inquiry remain useful across independently generated finite worlds, rather than only on the single hand-constructed G13 example?

## Benchmark design

```gaifia/multiworld_inquiry.py``` generates seeded synthetic worlds. Each world contains:
- A generated target concept and a finite set of competing candidate hypotheses.
- A training query partition whose labels are revealed only after each query is selected.
- A disjoint audit partition that is withheld from selection and checked only after inquiry ends.
- Paired runs of disagreement and seeded random selection using the same world and query budget.

The benchmark records query count, whether a candidate was selected, audit accuracy, exact audit adequacy and number of surviving hypotheses. It returns per-world results and per-strategy summaries. Seeds and configuration are explicit and deterministic.

## Measured result

The CI benchmark used 30 independently seeded worlds, five candidate hypotheses per world, 12 training queries, eight disjoint audit queries, and a maximum budget of 12 queries per strategy.

| Strategy | Worlds | Selected candidates | Exact audit passes | Mean queries |
|---|---:|---:|---:|---:|
| Disagreement | 30 | 30/30 | 30/30 | **2.40** |
| Random | 30 | 30/30 | 30/30 | 3.53 |

Both strategies achieved 100% exact agreement on the finite held-out audit partitions in this generated benchmark. Disagreement used 1.13 fewer queries on average (about 32% fewer than random) under the same query budget. This is a descriptive result on one benchmark generator, not a significance claim or proof of broad inquiry ability. The target hypothesis was deliberately included in each candidate set, and all labels were clean.

## Leakage boundary

The selector receives only the training query pool and its response mapping. Audit queries and labels are passed separately to the post-inquiry audit. The target hypothesis is present in the finite candidate set by construction; therefore this benchmark tests query selection among candidate hypotheses, not open-world hypothesis invention.

## Interpretation limits

- Synthetic finite binary-label worlds only.
- Clean oracle responses in this gate; no noise, missing answers, contradictory repeats or distribution-shift sweep yet.
- Candidate set contains the target; misspecification is not the focus of G19.
- Exact audit adequacy is measured on a finite held-out set, not a statistical confidence guarantee.
- Disagreement's pairwise split score is equivalent to a balanced partition objective under equal candidate weighting; no separately calibrated probabilistic information-gain claim is made.
- Random and disagreement are paired on identical worlds and budgets. No claim of superiority should be made until actual aggregate results are collected and reviewed.

## Implementation issue discovered and corrected\n\nThe first G19 test run failed because G18 passed only the remaining unasked queries into the selector while also passing earlier revealed labels. On the second inquiry round, the selector correctly rejected those earlier labels as belonging to queries outside the supplied pool. G19 exposed this multi-round interface defect. The robust inquiry loop now passes the full query pool; the selector itself excludes already asked items. The corrected full regression and benchmark passed in run 52145075925.\n\n## Pass/fail discipline

The test suite verifies paired world coverage, deterministic reproducibility, query/audit partition boundaries and invalid configuration rejection. CI success verifies implementation integrity, not a scientific performance win. The current descriptive result favours disagreement on this generator; further generators and controlled noise/missingness are required before generalizing.

## Next gate

G20 should add controlled response noise and missingness rates, repeated contradictory observations, candidate-set misspecification, and a shift-aware audit. Preserve paired seeds, equal budgets, and a final untouched audit partition. It should preserve paired seeds, equal budgets, and a final untouched audit partition.
