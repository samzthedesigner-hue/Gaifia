# G2 — Incremental Relational Inference

**Status:** Prototype committed; G0-G2 CI verified on 2026-12-27 (24 tests passed in run 12).  
**Date:** 2026-12-27

## Objective

Avoid repeatedly enumerating joins whose premises were all known before the latest inference round. Preserve the same least fixed point as the existing naive positive-Horn evaluator.

## Algorithm

The reference evaluator recomputes every rule body over the full known fact set each round.

The G2 evaluator maintains:
- `known`: all facts derived so far;
- `delta`: facts newly added in the previous round.

For each rule body position in turn, it evaluates a join where that position reads from `delta` and all other positions read from `known`. Therefore every candidate derivation includes at least one premise newly discovered in the preceding round. Candidate conclusions already in `known` are discarded. New conclusions form the next `delta`.

The process stops when no new facts are produced or a resource budget is exhausted. Budget exhaustion returns an explicit incomplete result.

This is semi-naive evaluation for finite, function-free, positive rules. It is not a general incremental truth-maintenance system: deletions, negation, aggregates, and maintenance of all independent proofs are not implemented.

## Implementation

- `gaifia/incremental.py`: `infer_semi_naive`
- `tests/test_g2_incremental.py`: differential and boundedness tests
- Existing `gaifia/reasoning.py` remains the straightforward reference evaluator.

## Tests added

- T102: semi-naive and naive closure agree on a transitive-closure example.
- T103: rule and fact ordering do not change the result.
- T104: multi-rule chains reach the same fixed point.
- T105: duplicate derivations do not duplicate facts.
- T106: budget exhaustion is explicit.
- T107: exhaustive comparison over all 64 directed-acyclic edge subsets of a four-node ordered graph.
- T108: on a fixed nine-edge chain, both evaluators return identical closures and the semi-naive evaluator performs fewer counted join attempts.

T107 is exhaustive only over that finite generated graph family, not a proof for all possible rule sets. T108 counts deterministic join attempts, not wall-clock speed; runtime and memory benchmarks remain necessary.

## Correctness boundary and known limitations

- The rule language remains safe, positive, function-free Horn clauses.
- No deletions or retractions; adding a fact is the only supported update model in this prototype.
- One proof is retained for each newly derived fact; all alternate justifications are not tracked.
- Semi-naive evaluation can still be expensive for high-arity joins or large deltas.
- The implementation currently imports private helper functions from the G1 reference module; these should become a stable internal join interface before the package grows.
- The algorithm is single-process and in-memory.
- No durable checkpoints or resume support.

## Next

1. Run the complete G0-G2 suite on GitHub Actions and inspect failures.
2. Add generated cyclic graph and randomized bounded-rule comparisons.
3. Add reproducible operation-count and wall-time benchmarks with environment metadata.
4. Introduce all-support proof tracking before deletion/retraction.
5. Add an explicit fact-insertion API that records the delta and provenance.
6. Only then design deletion/rederivation semantics.


## CI evidence

GitHub Actions run 52111874858 completed successfully for the G0-G2 suite. The log reports 24 tests run and OK, including the exhaustive 64-graph differential comparison and the operation-count comparison. This verifies the committed test suite, not correctness for all possible rule sets or production-scale performance.
