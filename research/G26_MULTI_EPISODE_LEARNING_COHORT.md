# G26 — Multi-episode acquisition cohort

**Date:** 2026-12-28  
**Status:** Implemented prototype; CI verification pending.

## Question

Can Gaifia execute more than one bounded experience-to-procedure learning episode against a single durable cognitive store, without allowing a failed or contradictory episode to prevent later independent episodes?

## Implementation

`gaifia/g26_learning_cohort.py` orchestrates multiple G24 cycles. Every episode has a unique identity, unique procedure identity, explicit provenance, training examples, and held-out validation examples. The existing G24 cycle still performs induction, validation, promotion, restart and held-out replay. All successful episodes write to the same persistent store, so a restart can recover the cohort's promoted procedures and experience records.

A malformed episode is isolated and reported; later episodes continue. A resource-budget stop remains deferred and is never counted as learning. Duplicate episode/procedure identities are rejected before any write.

## Controlled experiment

The test suite uses three distinct tasks from G14's existing bounded arithmetic grammar: addition, subtraction and multiplication. Each task has independent training and held-out input pairs. This is a deliberately narrow multi-task demonstration, not cross-domain transfer: the operator set and expression grammar are supplied in advance.

Adverse fixtures include contradictory duplicate inputs, a zero-step budget, duplicate episode IDs, persistent restart, and held-out transfer. The cohort test must demonstrate all three procedures are promoted and survive reopening before the gate can be called successful.

## Boundaries

- No pretrained weights, neural training, transformer, attention, Mamba or GPU dependency.
- No external datasets are downloaded and no licence claims are made for generated synthetic fixtures.
- G26 does not invent arithmetic operators or a new grammar.
- Multiple separate procedures in one store are not evidence of a shared abstract concept.
- A green unit-test run verifies only this bounded experiment. It does not establish broad competence, autonomous curriculum construction, or continuous training.

## Next

G27 should add a checkpointed scheduler that records episode cursor, budget state, store digest and deterministic replay metadata. It must survive forced interruption between episodes and prove exactly-once episode completion after restart.
