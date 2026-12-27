# G13 — Cost-bounded active inquiry

**Status:** Implemented and verified in GitHub Actions run 52139933062; all 74 repository tests passed, including six G13 tests. Test step: 1.845 seconds.

## Research question

Can Gaifia select which evidence to request next so that a small number of labels distinguish competing candidate explanations more efficiently than passive random sampling?

## Method

G13 treats candidate abstractions as an explicit finite hypothesis set. Each hypothesis predicts which contextual endpoint pairs are positive. The query pool contains candidate pairs, while an external oracle holds the labels.

Two strategies are compared:

1. Random baseline: seeded selection from the remaining pool.
2. Hypothesis disagreement: choose the pair that most evenly partitions the hypotheses still consistent with already revealed evidence, maximizing yes-votes multiplied by no-votes.

The selector receives only the hypotheses, query pool and labels revealed in earlier rounds. It does not receive the oracle-label mapping. The runner reveals a label only after a query is returned. Query selection is deterministic under ties and bounded by the shared resource budget.

## Why no separate uncertainty strategy yet?

If uncertainty is computed only from the proportion of committee hypotheses voting positive, binary vote entropy and hypothesis disagreement rank queries equivalently. Calling those two separate strategies would create a misleading comparison. A distinct uncertainty baseline should be added only if Gaifia develops an independently justified and calibrated uncertainty estimate.

## Tests

- Select a query that splits currently plausible hypotheses.
- Verify already revealed labels are excluded and used to filter the version space.
- Compare disagreement with 30 seeded random runs on a controlled finite hypothesis problem.
- Reject evidence inconsistent with every candidate.
- Verify budget exhaustion is explicit.
- Reject invalid strategy names and incomplete oracle pools.

## Limitations

- This is a controlled finite version-space experiment, not yet connected to G11/G12 motif proposals or a natural-world evidence source.
- The candidate set is supplied; G13 does not invent hypotheses.
- The oracle is deterministic and noiseless.
- The benchmark is small and synthetic; it tests query efficiency, not calibrated probability or general intelligence.
- A broader evaluation must use multiple generated worlds, noise, distribution shifts, candidate misspecification, equal query budgets and untouched final test labels.

## Literature-informed design

Active-learning literature distinguishes uncertainty-based, disagreement-based, expected-error-reduction and representative/diversity-aware strategies. It also warns that query methods can be outlier-sensitive and that evaluation can be misleading without careful baselines and leakage controls. See:

- Tharwat & Schenck, [A Survey on Active Learning](https://doi.org/10.3390/math11040820).
- Nguyen, Shaker & Hüllermeier, [How to measure uncertainty in uncertainty sampling for active learning](https://doi.org/10.1007/s10994-021-06003-9).
- Lüth et al., [Navigating the Pitfalls of Active Learning Evaluation](https://papers.neurips.cc/paper_files/paper/2023/hash/1ed4723f12853cbd02aecb8160f5e0c9-Abstract-Conference.html).

G13 is an initial active-inquiry mechanism test. It is not yet evidence that Gaifia can autonomously conduct open-ended research.


## Verified result

The controlled benchmark selected a hypothesis-discriminating query and identified the target hypothesis in two queries, while the 30 seeded random baseline runs averaged five queries (the fixed query budget). This is a result on one deliberately constructed finite hypothesis problem, not a general claim about active learning performance. The full regression passed 74/74 tests.
