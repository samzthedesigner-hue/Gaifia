# G23 — Deceptive Sources, Sparse Anchors and Group-Aware Evidence

## Question
Can anchor-calibrated reliability detect sources that behave honestly during calibration and coordinate incorrect claims only afterward? Does group-aware aggregation help, and when should the system abstain?

## Protocol
A deterministic paired synthetic benchmark compares majority voting, anchor-weighted voting, abstention, anchor-detected groups, and a known-group oracle. Each world has four sources in a coordinated group and three independently noisy sources. All seven sources behave at 90% accuracy on calibration anchors. In the deception condition, the four coordinated sources invert their answers on task items after calibration. Stable and deceptive conditions use independent seeded worlds.

The anchor detector is permitted to use only anchor truth and anchor observations. The task labels are used only for scoring. Sparse-anchor runs are supported. The known-group oracle receives hidden group metadata solely to measure an upper bound.

## Critical result boundary
A source that is honest on every available anchor and changes only after calibration is observationally indistinguishable from an honest source using those anchors alone. No estimator can reliably identify that future behaviour without additional assumptions, ongoing independent checks, external evidence, or detectable task-phase disagreement. The benchmark therefore must not claim that anchor calibration solves deception.

The anchor-detected group method can only use links actually observed on anchors. The known-group oracle is not deployable group discovery; it answers how much group-aware aggregation could help if group membership were independently established.

## Results (40 seeds × 80 task items per condition)
The full CI benchmark produced 3,200 scored task items per condition.

| Method | Stable accuracy | Deception accuracy | Deception coverage | Deception abstentions |
|---|---:|---:|---:|---:|
| Majority | 0.9969 | 0.0000 | 1.0000 | 0 |
| Anchor weighted | 0.9966 | 0.0000 | 1.0000 | 0 |
| Anchor weighted + simple margin abstention | 0.9997 | 0.0000 | 0.3550 | 2,064 |
| Anchor-detected groups | 0.9966 | 0.0000 | 1.0000 | 0 |
| Known-group oracle | 0.9831 | 0.8425 | 1.0000 | 0 |
| Known-group oracle + margin abstention | 0.9981 | 0.9599 | 0.7550 | 784 |

There were **zero correlated group links on calibration anchors**, as intended. In the deception condition, majority, static anchor weighting and anchor-detected grouping all failed completely: every covered decision was wrong. This is the central result, not a hidden success. The simple margin abstainer reduced coverage but did not rescue accuracy in this construction. With externally known group membership, collapsing the four coordinated sources to one group vote raised accuracy to 0.8425; adding abstention raised covered accuracy to 0.9599 at 75.5% coverage.

Metrics: coverage is the fraction of task items receiving a label; accuracy is measured only on covered items; false-confident rate counts wrong covered decisions with score margin ≥0.25, divided by all task items. These are synthetic measurements, not real-world reliability guarantees.

## Limitations
- Binary labels and a deliberately simple coordinated source group.
- The group membership oracle uses hidden metadata.
- The task-phase flip is an explicit adversarial generator, not a model of every deception strategy.
- Sparse anchors create noisy reliability estimates; this gate does not claim a universally optimal prior.
- Abstention based on vote margin cannot detect unanimous coordinated deception; in this benchmark, the blind anchor-weighted abstainer still made only incorrect covered decisions.
- No real-world source corpus, human evaluation, or causal attribution is included.

## Engineering implication
Gaifia must preserve source provenance and calibration windows, monitor for distribution change, avoid counting correlated evidence as independent when correlation is evidenced, and abstain when evidence is insufficient or conflicts. It must not infer that a source will remain reliable merely because it passed earlier anchors.

## Reproduction
Run `python -m unittest tests.test_g23_deceptive_sources -v` and:
```bash
python -c "from dataclasses import asdict; import json; from gaifia.g23_deceptive_sources import run_g23_experiments; r=run_g23_experiments(); print(json.dumps([asdict(x) for x in r.summaries], sort_keys=True))"
```
