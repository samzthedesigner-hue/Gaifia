# G21 — Anchor-calibrated source reliability

**Status:** Implemented and verified. GitHub Actions run [52147282227](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52147282227) passed 118 tests and executed G19, G20 and G21 benchmarks.

## Research question

Can Gaifia distinguish sources that are consistently reliable, weak, or adversarial by comparing their claims against a separate set of verified anchor observations—and does reliability-weighted aggregation improve decisions without overstating confidence?

## Implementation

`gaifia/g21_source_reliability.py` adds:
- Beta-smoothed per-source accuracy estimates from labelled anchor items only.
- Explicit handling of missing source observations.
- Majority-vote and reliability-weighted aggregation.
- Inversion/down-weighting of sources whose estimated reliability is below 0.5.
- Abstention when the aggregate vote margin is below a configurable threshold.
- Brier score and expected calibration error (ECE) diagnostics on a disjoint task set.

The task ground truth is used only for evaluation. It is not passed to source-profile estimation or evidence aggregation.

## Benchmark conditions

- Independent source errors.
- Correlated errors: a shared per-item shock flips all sources together, in addition to independent source noise.
- Adversarial source: one source has a deliberately low true accuracy.

Four sources are simulated with different reliability levels. Each world uses a labelled anchor partition to estimate source reliability and a separate task partition to evaluate majority and weighted aggregation.

## Metrics

Coverage, accuracy among non-abstained decisions, Brier score, and ECE. The full regression and all benchmark stages passed: 118 tests, zero failures. Vote scores are not guaranteed calibrated probabilities; these metrics test whether the scores behave like useful confidence estimates on held-out synthetic items.

## Measured results

Run 52147282227 used 30 seeds per condition, 20 labelled anchors, 40 held-out task items, four sources and a 0.60 abstention threshold. Each method therefore scored 1,200 task items per condition.

| Condition | Method | Coverage | Accuracy when covered | Brier | ECE |
|---|---|---:|---:|---:|---:|
| Independent errors | Majority | 70.8% | 93.1% | 0.131 | 0.128 |
| Independent errors | **Anchor-weighted** | **90.1%** | **96.5%** | **0.064** | **0.102** |
| Correlated errors | Majority | 75.2% | **77.4%** | 0.199 | **0.119** |
| Correlated errors | Anchor-weighted | **89.5%** | 76.2% | **0.199** | 0.154 |
| Adversarial source | Majority | 61.8% | 89.1% | 0.167 | 0.129 |
| Adversarial source | **Anchor-weighted** | **95.4%** | **98.8%** | **0.035** | **0.086** |

Interpretation:
- Anchor weighting improved coverage, accuracy, Brier score and ECE under independent errors.
- It strongly improved performance when one source was consistently adversarial, because anchor observations identified and inverted that source.
- Under correlated errors, weighting increased coverage but did not improve accuracy; ECE worsened. Several sources can be wrong together, so source-count and per-source historical accuracy are not enough.
- These are synthetic finite-world averages. The vote score is not a calibrated posterior probability, and ECE depends on the chosen bins.

## Defects exposed and corrected

1. The first reliability test expected 0.25 for a source with zero correct answers among three observed anchors. With Beta(1,1) smoothing the correct estimate is (0+1)/(3+2) = 0.20. The test expectation was corrected; the implementation was correct.
2. The first benchmark returned zero coverage because the generator represented task observations as source-to-item maps while the aggregator consumed item-to-source maps. The benchmark exposed the orientation mismatch; the task observations are now transposed before aggregation, and a test requires nonzero coverage.
3. The first correlated-error generator applied separate random flips per source. It was corrected to generate one shared per-item shock that affects all sources, in addition to independent source noise.

Runs 100–102 failed on the incorrect 0.25 test expectation. After correction, run 103 passed the full tests; runs 104 and 105 passed after the task-observation orientation fix and nonzero-coverage assertion. The final benchmark is run 105.

## Limits

- Source reliability is estimated from verified anchors; this does not solve reliability estimation when no trustworthy labels or anchors exist.
- Beta-smoothed accuracy assumes each source's behaviour is sufficiently stable between anchor and task items.
- Shared-shock errors test one simple correlated-noise model, not collusion or adaptive adversaries.
- ECE depends on binning and finite sample size; it is descriptive.
- No natural-language source credibility, provenance graph, or open-web fact verification is implemented.

## Next research

G22 should test source drift between anchors and task data, sparse anchors, deceptive sources that behave well on anchors and change later, and whether reliability estimates need time/context-specific versions. It should also develop methods for detecting correlated source groups rather than treating each source as independent. Preserve disjoint evaluation labels and compare against unweighted majority, single best source, and abstention-only baselines.
