# G28 — N-ary compositional function induction

**Date:** 2026-12-28  
**Status:** Implemented; verified in GitHub Actions run 140 (159 tests, zero failures).

## Research question

Can the learner infer a reusable integer procedure when the task has more than two inputs and the target is not limited to addition, subtraction, or multiplication of a fixed pair?

## Change

G28 adds `gaifia/g28_nary_induction.py`, a separate bounded learner that:
- Accepts a declared input tuple of arbitrary positive arity (subject to explicit search budgets).
- Builds structured expressions over indexed variables and optional integer constants.
- Searches compositionally over addition, subtraction, multiplication, minimum and maximum.
- Canonicalizes associative/commutative expression forms so alternate parenthesizations do not create false ambiguity.
- Scores candidates against examples, reports ambiguity, and refuses to select when search is incomplete.
- Enforces candidate, step, depth, wall-time and magnitude limits through the existing resource-budget substrate.

Tests cover three-input sum induction and transfer to unseen positive/negative inputs, three-input minimum and maximum, invalid arity, duplicate examples, out-of-range variables, and budget exhaustion.

## What this establishes

It expands the executable learning grammar beyond two fixed input variables and beyond the three G14 operators. It tests compositional reuse of learned expressions over unseen input tuples.

## What it does not establish

This remains symbolic integer-function induction in a declared grammar. It does not infer arbitrary operators, discover an unrestricted programming language, parse natural language, learn from raw datasets, or demonstrate general intelligence. It is not yet connected to G27's persistent experience-acquisition/promotion cycle. That integration is a separate required step before calling G28 a continuous training curriculum capability.

## Verification

Five G28 tests passed in the 159-test full regression. The CI job also passed the G19–G23 benchmarks and G27 bounded-session smoke experiment.

Run: https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52315802401
