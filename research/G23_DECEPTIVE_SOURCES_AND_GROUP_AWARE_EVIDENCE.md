# G23 — Deceptive Sources, Sparse Anchors and Group-Aware Evidence

## Question
Can anchor-calibrated reliability detect sources that behave honestly during calibration and coordinate incorrect claims only afterward? Does group-aware aggregation help, and when should the system abstain?

## Protocol
A deterministic paired synthetic benchmark compares majority voting, anchor-weighted voting, abstention, anchor-detected groups, and a known-group oracle. Each world has four sources in a coordinated group and three independently noisy sources. All seven sources behave at 90% accuracy on calibration anchors. In the deception condition, the four coordinated sources invert their answers on task items after calibration. Stable and deceptive conditions use independent seeded worlds.

The anchor detector is permitted to use only anchor truth and anchor observations. The task labels are used only for scoring. Sparse-anchor runs are supported. The known-group oracle receives hidden group metadata solely to measure an upper bound.

## Critical result boundary
A source that is honest on every available anchor and changes only after calibration is observationally indistinguishable from an honest source using those anchors alone. No estimator can reliably identify that future behaviour without additional assumptions, ongoing independent checks, external evidence, or detectable task-phase disagreement. The benchmark therefore must not claim that anchor calibration solves deception.

The anchor-detected group method can only use links actually observed on anchors. The known-group oracle is not deployable group discovery; it answers how much group-aware aggregation could help if group membership were independently established.

## Metrics
The benchmark reports coverage, accuracy among covered decisions, high-margin wrong-decision rate, and abstention count. These are aggregated across paired seeds. Synthetic results do not establish real-world source reliability.

## Limitations
- Binary labels and a deliberately simple coordinated source group.
- The group membership oracle uses hidden metadata.
- The task-phase flip is an explicit adversarial generator, not a model of every deception strategy.
- Sparse anchors create noisy reliability estimates; this gate does not claim a universally optimal prior.
- Abstention based on vote margin cannot detect unanimous coordinated deception.
- No real-world source corpus, human evaluation, or causal attribution is included.

## Engineering implication
Gaifia must preserve source provenance and calibration windows, monitor for distribution change, avoid counting correlated evidence as independent when correlation is evidenced, and abstain when evidence is insufficient or conflicts. It must not infer that a source will remain reliable merely because it passed earlier anchors.

## Reproduction
Run `python -m unittest tests.test_g23_deceptive_sources -v` and:
```bash
python -c "from dataclasses import asdict; import json; from gaifia.g23_deceptive_sources import run_g23_experiments; r=run_g23_experiments(); print(json.dumps([asdict(x) for x in r.summaries], sort_keys=True))"
```
