# G3 — Bounded Relational Rule Induction

**Status:** Initial bounded prototype committed; GitHub Actions run 17 passed all 34 repository tests on 2026-12-27.  
**Date:** 2026-12-27

## Objective

Test whether Gaifia can acquire a reusable relational procedure from labelled examples rather than being handed the rule. This is the first actual candidate-induction experiment, not a claim of general learning or natural-language understanding.

## Hypothesis space

The first learner searches a finite, inspectable grammar: two binary background relations composed through a shared, typed middle entity. It varies predicate choice and argument orientation, then constructs a candidate positive Horn rule for the labelled binary target relation.

This deliberately narrow space can express patterns such as:

`parent(X,Y) ∧ parent(Y,Z) → grandparent(X,Z)`

The learner does not contain that rule as a special case. It enumerates eligible relation compositions from the available predicate signatures.

## Learning protocol

1. Supply background facts, positive target examples, and explicit negative target examples.
2. Keep target labels out of background facts to prevent leakage.
3. Generate bounded typed candidate rules.
4. Evaluate each candidate with the G1 reference inference engine.
5. Score positive coverage, missed positives, and negative coverage.
6. Return inspectable candidates; do not automatically promote them.
7. Apply an accepted candidate to new entities with no target labels and test transfer.

## Safety and limits

- Candidate enumeration and inference share explicit resource budgets.
- Budget exhaustion returns an incomplete result.
- The search space is limited to two-link binary relational compositions; it cannot discover arbitrary rules, recursion, constants, arithmetic, negation, or longer programs.
- The initial prototype uses the training labels to score candidates. A separate held-out entity application test is required; the prototype does not yet implement a formal train/validation/test split manager.
- Multiple rules may fit the same examples. A candidate that fits is not necessarily the true causal or semantic explanation.
- Candidate acceptance is not yet a durable learning transaction; no persistent memory, provenance records, dependency invalidation, or rollback is integrated.

## Initial synthetic experiment

The curriculum describes parent relations, with colleague relations as distractors. Positive and negative grandparent pairs are provided. The expected candidate must cover every positive and no negative. A selected candidate is then applied to a new Harry–Ian–Jane chain without providing its grandparent label.

The test is designed to falsify memorization: the new pair is not present in the target labels and must be derived by composing the learned relation pattern.

## Required next gates

1. Execute G0–G3 tests on a real runner and record the exact result.
2. Add randomized generated relational curricula and adversarial distractors.
3. Add train/validation/test split handling and candidate selection without test leakage.
4. Add counterexample-guided refinement and revision across successive learning episodes.
5. Benchmark candidate growth and inference work as predicate count and relation arity grow.
6. Add durable candidate/provenance records only after the candidate semantics are stable.

A successful synthetic test would establish only narrow relational rule induction within this grammar—not broad concept learning, language understanding, or general intelligence.


## CI evidence

GitHub Actions run 52111879553 checked out commit 3ac8a72995827790b14cdaa319e61546290314ad. The complete suite reported 30 tests run and OK, including all six G3 tests. The held-out application test uses new entity names and no target labels for the new pair. This is a narrow synthetic transfer test, not an independent benchmark or broad learning claim.


The subsequent multi-episode revision tests are recorded in the G4 note. Run 17 checked out commit 24a5b07b44a03fa7461c06f58dd65e50cf91c9ac and reported 34 tests, OK.
