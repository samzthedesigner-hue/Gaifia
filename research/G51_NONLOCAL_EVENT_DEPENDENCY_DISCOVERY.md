# G51 — Non-local Event-Dependency Discovery

**Status:** Implemented and regression-verified in G0-G53 run 53012135465 (392 tests passed).

## Research question

Can recurring relationships between separated events be discovered without reducing experience to contiguous windows or using literal actor/action names?

## Mechanism

G51 enumerates ordered endpoint pairs separated by one or more intervening events. Each candidate records two independently testable identity relations—whether the endpoint actors match and whether the endpoint actions match—plus the exact number of intervening events. Event order is preserved. Literal symbols are not stored in the candidate.

Candidates are mined from training episodes only, with support counted once per episode. The resulting vocabulary is frozen and transformed into binary episode features. G46 performs training/validation selection and one-time sealed final evaluation. Resource limits bound event scans, candidates and output size. If support is insufficient or a budget is exhausted, G51 abstains.

This creates competing structural explanations (actor continuity, action recurrence, both, neither, at different separations). G46 can select among the resulting feature combinations on validation data; final-test labels cannot revise the vocabulary or selected hypothesis.

## Test coverage

- Non-adjacent actor continuity transfers across renamed synthetic domains.
- Actor/action identity comparisons are invariant to symbol renaming.
- Training-only vocabulary is unchanged by final-test perturbations.
- Partition identity overlap is rejected.
- No-pattern and budget-exhaustion cases abstain.
- Invalid limits and malformed relation types are rejected.

## Interpretation and limits

G51 discovers temporal co-occurrence structure, not causal links. A repeated actor or action may be coincidental, externally driven, or confounded. Exact gap length is deliberately explicit: inserting or deleting events can change which dependency feature applies. This version does not model the content or meaning of intervening events, infer latent goals, learn arbitrary temporal operators, or autonomously gather experience. Its input remains structured event records with caller-provided labels.

Passing synthetic tests demonstrates only this bounded structural capability—not causal understanding or general intelligence.

## Next gate

G52 should compare richer competing explanations, including whether intervening events support, contradict, or merely coexist with an endpoint dependency. It should introduce explicit negative evidence and counterfactual perturbations without upgrading correlation to causation.
