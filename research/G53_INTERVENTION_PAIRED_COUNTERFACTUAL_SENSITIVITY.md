# G53 — Intervention-Paired Counterfactual Sensitivity

**Status:** Implemented and regression-verified in G0-G53 run 53012135465 (392 tests passed).

## Research question

Can Gaifia move beyond observational co-occurrence by evaluating whether an explicitly assigned intervention changes a candidate event relation, and whether that relation change tracks an outcome change in matched control/treatment experiences?

## Protocol

G53 accepts matched `InterventionPair` records. Each pair contains a control episode, a treated episode, one intervention identifier, and an explicit randomized-assignment attestation. Every partition must use the same intervention, have globally disjoint pair and episode IDs, and contain both outcome-changed and outcome-unchanged pairs.

Candidate non-local relations are mined label-blind from training arms only using G51's bounded grammar. For each pair, G53 records whether each frozen relation is present in one arm and absent in the other. That relation-change indicator becomes a feature; the pair target is whether the observed outcome label changed between arms. G46 chooses a feature and condition on training/validation, then evaluates the frozen choice once on the sealed final-test pairs. Training evidence retains true/false positives and negatives.

## Interpretation

Randomized assignment, if genuine and correctly implemented, can support an estimate of the total effect of the specified intervention under suitable design assumptions. G53 does not independently verify randomization, treatment fidelity, no interference, matched-pair validity, outcome measurement, or missingness. The selected relation is a post-intervention structural correlate of outcome change. This is not proof that the relation mediates the intervention's effect: mediator identification requires additional assumptions and dedicated designs.

Therefore G53 reports intervention sensitivity and counterfactual-pair evidence, not a discovered causal mechanism. It abstains when there is no recurring training relation, insufficient class coverage, validation cannot select a positive relation-change condition, or resource limits are reached.

## Tests

Synthetic tests cover intervention-sensitive relation detection, symbol renaming, randomized-assignment enforcement, intervention identity consistency, partition isolation, final-test non-leakage, and budget exhaustion.

## Limits and next gate

Inputs remain caller-structured events with caller-provided outcomes and intervention metadata. G53 does not infer interventions from passive observation, discover arbitrary causal graphs, or autonomously gather experiments. The next research gate was subsequently redirected by project decision to G54 cognitive-capacity calibration. Temporal prediction with explicit forecast horizons, prediction-time cutoffs, and strict prevention of future-information leakage remains an open research direction.
