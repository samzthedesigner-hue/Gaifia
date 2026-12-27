# G14 — Cross-domain procedural learning: bounded arithmetic programs

**Status:** Implemented; verified in GitHub Actions run 52141065522. The full G0–G14 regression passed 81 tests in 2.626 seconds, including seven G14 tests.

## Research question

Can a bounded example-driven learner acquire a small executable mathematical procedure, apply it to unseen numerical inputs, and revise its hypotheses when a counterexample arrives?

## Mechanism

G14 introduces a separate, inspectable arithmetic-expression grammar:
- Variables: `x`, `y`.
- Constants: bounded integer values supplied to the learner.
- Operators: addition, subtraction, multiplication.
- Expressions limited by a maximum operator count (up to three).
- Exact integer evaluation with a configurable magnitude limit.
- Candidate, step, depth and wall-time limits supplied through the shared resource budget.

The learner receives input/output examples, not the target expression. It enumerates grammar-bounded candidates, scores them against the examples, retains exact fits, and selects only a unique minimum-complexity exact fit. If multiple equally simple procedures fit, it reports ambiguity rather than pretending the evidence identifies one. If search exhausts its budget, it returns no selected candidate.

Generated expressions are interpreted by Gaifia's own restricted evaluator; arbitrary Python code is never executed.

## Tests and results

Seven G14 tests cover:
1. Learn addition from examples and apply it to inputs outside the training range.
2. A generated cross-family transfer benchmark over addition, subtraction, multiplication and square-plus, using disjoint training and held-out input pairs.
3. Underspecified evidence produces an explicit ambiguity result.
4. A counterexample filters a previously consistent multiplication hypothesis while retaining addition.
5. A target outside the configured grammar yields no exact candidate.
6. Candidate-budget exhaustion never selects a partial winner.
7. Integer magnitude limits are enforced.

**Verified CI:** run 52141065522; 81 repository tests passed, 0 failed; full test step 2.626 seconds. The four-family benchmark tests exact predictions on held-out input pairs that do not overlap training pairs. The exact-pair memorizer baseline has zero coverage on those held-out pairs by construction.

## What this establishes

The same project can now learn and execute small procedures in two materially different formal representation families:
- relational Horn-rule/graph procedures (G3–G13);
- arithmetic expression procedures (G14).

This is initial cross-domain evidence that the project need not be restricted to relational graph patterns. It is not yet evidence of broad mathematical reasoning, language understanding, autonomous curriculum learning, or general intelligence.

## Limitations

- The primitive arithmetic operators and expression grammar are supplied; Gaifia does not discover arithmetic or invent new primitive operations.
- The grammar is tiny and bounded. It excludes division, exponentiation, conditionals, recursion, loops, vectors, symbolic algebra, units and proofs.
- Integer examples are noiseless; no probabilistic/noisy-label handling is implemented.
- The learner does not autonomously generate examples or choose which arithmetic examples to request.
- The test benchmark is deterministic and synthetic; broader random-seed, distribution-shift and adversarial evaluation remains necessary.
- This is candidate induction, not durable competence promotion. Persistence, provenance-aware storage and rollback remain open work.
- Search cost is bounded and counted, but this run is not a phone benchmark and does not establish mobile feasibility.

## Architectural implication

G14 supports retaining a representation-independent learning/evaluation interface as an architectural hypothesis, while keeping each domain's representation and candidate grammar explicit. The next critical test is whether relational and arithmetic procedures can be stored, revised and reused through one persistent cognitive state and controller—not merely coexist as separate modules.

## Training status

G14 is an algorithmic procedure-learning experiment, not neural-weight training. It learns candidate expressions from examples and tests them on held-out numerical inputs. The next stage should strengthen repeated-seed and distribution-shift evaluation before treating this capability as reliable.
