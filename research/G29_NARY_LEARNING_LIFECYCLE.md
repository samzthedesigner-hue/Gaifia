# G29 — End-to-end n-ary learning lifecycle

**Date:** 2026-12-28  
**Status:** Implemented; verification pending.

## Objective

Connect G28's expanded n-ary expression learner to Gaifia's shared procedure lifecycle so that it acquires experiences, learns from examples, validates on disjoint held-out inputs, promotes durable competence and replays it after reopening persistent memory.

## Implementation

- Added `NaryExpressionAdapter` to the closed G17 procedure registry. It serializes structured expression trees, validates held-out examples and executes only the registered bounded expression grammar.
- Added `run_nary_learning_cycle` in `gaifia/g29_nary_learning_cycle.py`.
- The cycle rejects duplicate/overlapping splits before writing, persists provenance-linked source experience, runs G28 under explicit budgets, rejects ambiguity/incomplete search, validates independently, promotes through the common lifecycle, reopens the cognitive store and replays held-out examples.
- If interrupted after experience acquisition, the same input and provenance safely reuse that record. Changed inputs cannot overwrite it.
- Budget exhaustion is reported as deferred and never promoted as competence.

## Tests

Five end-to-end tests cover:
1. Three-input sum induction, persistent promotion and post-restart held-out replay.
2. Held-out failure blocks promotion while retaining the source experience.
3. Overlapping train/validation inputs are rejected before any write.
4. Simulated interruption after acquisition resumes safely; changed resume input is rejected.
5. Candidate-budget exhaustion is deferred and does not promote a procedure.

## Boundary

This is a genuine extension of the executable learning cycle to the G28 n-ary integer-function grammar. The operator vocabulary remains explicitly bounded (addition, subtraction, multiplication, min and max); it is not general programming, natural-language understanding, arbitrary-domain learning, or general intelligence. G27's current session manifest still uses the G26 arithmetic episode type; integrating multiple domain adapters into a single resumable curriculum remains future work.
