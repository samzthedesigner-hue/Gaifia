# G31 — Relational chain learning in the shared training session

**Date:** 2026-12-28  
**Status:** Implemented; verified in GitHub Actions run 159 (171 tests, zero failures).

## Objective

Connect the existing bounded relational chain learner to the same persistent experience-to-competence lifecycle and resumable multi-domain session used by arithmetic and n-ary expression tasks.

## Implementation

- Added typed `RelationalLearningEpisode` and `run_relational_learning_cycle`.
- The cycle acquires provenance-linked background facts and labelled examples, induces bounded typed relation chains, rejects incomplete or ambiguous searches, validates on held-out evidence, promotes through the shared `RelationalRuleAdapter`, reopens persistent memory and replays the held-out task.
- Training and validation labels must be disjoint, and training/validation entity sets must be disjoint to prevent entity leakage.
- The G27/G30 session runner now dispatches arithmetic, n-ary expression and relational-chain episodes under one fixed manifest and durable pause/resume journal.
- A process interruption after relational experience acquisition can resume without reacquiring or overwriting the experience.

## Tests

Tests cover relational induction and durable replay, leakage rejection before writes, interruption recovery, and one session that learns two-input arithmetic, three-input addition and a relational grandparent-chain rule across separate invocations.

Run: https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52316841452

## Boundary

This adds a third validated adapter, but it remains bounded linear relational-chain induction over supplied typed facts and labels. It does not yet learn branching relational structures through the durable lifecycle, acquire raw datasets, or demonstrate transfer between relational and arithmetic representations.
