# G24 — First unified developmental learning cycle

**Status:** Implemented; awaiting GitHub Actions verification.  
**Date:** 2026-12-27  
**Purpose:** Connect existing induction, validation, persistent memory and safe execution into one repeatable training cycle.

## Lifecycle implemented

`experience -> interpretation/partition -> candidate induction -> held-out validation -> consolidation -> restart replay -> monitored-use readiness`

The new `gaifia/g24_learning_cycle.py` orchestrates the G14 arithmetic inducer, G15 persistent cognitive store and G17 shared procedure lifecycle. It records the acquired training and validation experience with provenance, insists on disjoint input pairs, induces a structured expression from training examples only, validates through the registered arithmetic adapter, persists only a passing candidate, reopens the store, and replays every held-out example before reporting readiness.

A failed or ambiguous attempt retains its acquired experience but does not promote a procedure. Budget exhaustion is reported as deferred. The expression grammar remains closed and bounded; no generated Python or arbitrary code is executed.

## Tests added

- Full end-to-end acquisition, induction, held-out validation, persistence, restart and replay.
- Training/validation overlap rejection before any write.
- Ambiguous evidence retains experience but does not promote a procedure.
- Resource-budget exhaustion defers promotion and retains experience.

## What this proves

It is the first executable orchestration of a complete narrow developmental learning lifecycle in Gaifia. A new arithmetic procedure is inferred from examples, checked on unseen input pairs, stored and reloaded, and then used through the shared procedure API.

## What this does not prove

- It is not a general-purpose trainer or broad-domain intelligence.
- It does not yet autonomously invent the arithmetic grammar or operators.
- The arithmetic task family is small and synthetic.
- The validation split is supplied by the curriculum/test harness; it is not yet an autonomous adversarial curriculum.
- The cycle is synchronous and local-file based; it is not yet a resumable continuous trainer, multi-process safe store, or distributed training service.
- Experience is recorded, but automatic consolidation across multiple episodes, concept formation, selective forgetting, and cross-domain learning remain unimplemented.
- The procedure is a bounded symbolic expression, not a neural model or a general program.

## Next launch-critical gates

1. G25: curriculum/experience stream with dataset provenance, licensing and quality gates.
2. G26: multi-episode accumulation and revision across tasks, not one isolated induction.
3. G27: checkpointed resumable training scheduler with interruption/recovery tests.
4. G28: broad held-out evaluation and regression gates.
5. Integrate resource telemetry and long-running run orchestration before the December 31 continuous-run target.
