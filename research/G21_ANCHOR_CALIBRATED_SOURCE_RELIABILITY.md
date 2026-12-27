# G21 — Anchor-calibrated source reliability

**Status:** Implementation and focused tests committed; full CI and benchmark results pending.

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

Coverage, accuracy among non-abstained decisions, Brier score, and ECE. Vote scores are not guaranteed calibrated probabilities; these metrics test whether the scores behave like useful confidence estimates on held-out synthetic items.

## Limits

- Source reliability is estimated from verified anchors; this does not solve reliability estimation when no trustworthy labels or anchors exist.
- Beta-smoothed accuracy assumes each source's behaviour is sufficiently stable between anchor and task items.
- Shared-shock errors test one simple correlated-noise model, not collusion or adaptive adversaries.
- ECE depends on binning and finite sample size; it is descriptive.
- No natural-language source credibility, provenance graph, or open-web fact verification is implemented.

## Next research

G22 should test source drift between anchors and task data, sparse anchors, deceptive sources that behave well on anchors and change later, and whether reliability estimates need time/context-specific versions. Preserve disjoint evaluation labels and compare against unweighted majority, single best source, and abstention-only baselines.
