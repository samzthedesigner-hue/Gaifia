# G52 — Competing Explanations and Evidence-Based Rejection

**Status:** Implemented and regression-verified in G0-G53 run 53012135465 (392 tests passed).

## Research question

Can Gaifia maintain multiple explanations for a recurring non-local event pattern, expose contradictory examples, reject weak candidates, and select only after independent validation?

## Mechanism

G52 consumes G51's label-blind, training-only non-local dependency vocabulary. For every dependency it constructs two explicit competing explanations: the relation's presence predicts the positive class, or its absence predicts the positive class. The literal event symbols remain opaque.

For each candidate, G52 records true-positive, false-positive, true-negative and false-negative training episode IDs. A configurable minimum training accuracy rejects explanations whose contradictions exceed the allowed tolerance. Survivors become separate boolean features and are compared by G46 using training and validation only. One frozen validation-selected explanation is evaluated on the sealed final test. Final-test outcomes never change candidate generation, filtering or selection.

The result retains rejected explanations and their counterevidence, rather than silently discarding them. Resource exhaustion and absence of viable explanations cause abstention.

## Evidence and tests

Tests cover competing polarity, explicit false-positive evidence, validation selection, training-only candidate generation under final-test perturbation, partition identity isolation, invalid thresholds and budget exhaustion.

## Limits

This is supervised structural hypothesis comparison over a fixed G51 grammar, not autonomous causal discovery. Labels and structured event boundaries are supplied by the caller. The presence/absence polarity is a deliberately small explanation family; G52 does not invent arbitrary mechanisms, model confounders, or prove that an event caused an outcome. Accuracy on synthetic partitions does not establish generalization to independent real-world domains.

## Next research gate

G53 should test candidate causal mechanisms against interventions and counterfactuals, while explicitly separating observational association, intervention evidence and causal claims. It must abstain when intervention assumptions or coverage are insufficient.
