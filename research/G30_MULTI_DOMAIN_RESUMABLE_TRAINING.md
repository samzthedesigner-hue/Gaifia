# G30 — Multi-domain resumable training sessions

**Date:** 2026-12-28  
**Status:** Implemented; verified in GitHub Actions run 149 (167 tests, zero failures).

## Objective

Remove the single-domain restriction from the G27 session runner and allow one persistent training session to schedule both the original two-input arithmetic learner and the G29 n-ary expression learner.

## Implementation

- Added typed `NaryLearningEpisode` manifests.
- Extended G27's manifest serialization and digest to bind each episode's domain, training/validation data, provenance, grammar limits and n-ary magnitude limit.
- The same pause/resume journal now dispatches arithmetic episodes to G24 and n-ary episodes to G29.
- Existing restart recovery recognizes a previously promoted procedure only when its source experience record is also present.
- Session order and manifest digest remain fixed across invocations; changing an episode's domain or content is rejected.

## Tests

- One session learns a two-input addition task, pauses, reopens the persistent store, then learns a three-input addition task.
- A simulated interruption during n-ary learning resumes from the already acquired experience.
- Changing the episode domain under an existing session ID is rejected.

Run: https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52316361673

## Boundary

This is multi-adapter scheduling for two related symbolic integer-function grammars, not a general domain-agnostic learner. It does not yet connect relational rule induction, natural language, programming tasks or external datasets to the session. The shared scheduler can be extended only as new adapters demonstrate their own acquisition, validation and durable replay contracts.
