# G14 — Cross-domain procedural learning: bounded arithmetic programs

**Status:** Research protocol drafted; not implemented or tested yet.

## Research question

Can the same example-driven learning lifecycle used for relational procedures acquire a small executable mathematical procedure, then apply it to unseen inputs and revise it when counterexamples arrive?

This is deliberately a narrow bridge experiment. Passing it would show one additional form of procedural learning, not mathematical understanding in general.

## Why this experiment

G0–G13 are concentrated on relational facts, graph patterns and evidence selection. That concentration risks optimizing Gaifia around one representation family. Before adding more relational features, test whether a shared learning loop can work over a different representation and task type.

## Proposed task

Use small integer input/output examples for hidden binary functions drawn from a restricted expression grammar. Initial grammar candidates:

- Variables: x, y
- Constants: a small bounded integer set
- Operators: addition, subtraction, multiplication
- Bounded expression depth and integer magnitude

The target function is generated independently for each trial. The learner receives only training examples and the declared primitive grammar—not the target expression or validation/test outputs.

## Required protocol

1. Generate multiple target expressions with controlled depth and avoid duplicate/equivalent targets where feasible.
2. Split input pairs into train, validation and untouched test sets; keep test outputs inaccessible until final scoring.
3. Synthesize candidate expressions under explicit candidate, step, depth and wall-time budgets.
4. Select candidates using training evidence only; use validation only for a predeclared tie-break/selection policy.
5. Freeze the candidate before test evaluation.
6. Add sequential counterexamples and verify the previous candidate is rejected or revised without destroying unrelated accepted procedures.
7. Test transfer to input values outside the training range, not merely new identifiers.
8. Compare against:
   - exact input/output lookup memorization;
   - simple constant/identity baselines;
   - a transparent grammar-enumeration upper bound where appropriate.
9. Run repeated deterministic seeds and report exact-match accuracy, candidate-search cost, expression size, false-fit rate, and budget exhaustion.
10. Include adversarial cases: underspecified examples, ambiguous functions, noisy labels, overflow/magnitude bounds, and targets outside the grammar.

## Critical safeguards

- A finite set of examples never uniquely determines an arbitrary function. The report must state the grammar/prior assumptions and identify observationally equivalent candidates.
- Do not claim the learner discovered arithmetic itself: the operators and expression grammar are supplied.
- Do not expose validation/test labels to candidate generation.
- Do not promote a candidate merely because it fits training examples.
- If search is incomplete, return an incomplete result rather than a false negative or winner.
- Use exact integer semantics and explicit overflow/magnitude limits.
- Keep this experiment separate from G3–G13 so regressions remain attributable.

## Pass criteria

A meaningful pass requires repeated held-out exact transfer across several generated target families, explicit ambiguity handling, successful counterexample revision, fair baselines, and bounded resource use. A single hand-picked addition example is not sufficient.

## Architectural implication

If successful, the result supports a shared procedural-learning interface over at least two representation families: relational rules and arithmetic expressions. If it fails, analyze whether the failure is due to search, representation, evidence ambiguity, or the learning lifecycle before adding a new subsystem.

## Training status

No G14 training run has been performed. G14 is a proposed experiment only. G13 is the latest verified active-inquiry experiment.
