# Training expansion — two implementation batches

This plan separates the work required to turn the current narrow pilot into a
real developmental training pipeline. It does not treat blueprint prose or a
green smoke test as evidence of broad competence.

## Batch 1 — provider intake and curriculum integrity (G77–G80)

1. Bind every provider stream to an immutable dataset revision and provider
   licence/access metadata.
2. Require an explicit, revision-bound review record covering rights, safety,
   privacy, benchmark contamination and quality.
3. Normalize only explicitly registered task schemas. Preserve stable example
   IDs, source-family group IDs and source locators. Reject unknown task types.
4. Enforce hard byte/row limits, duplicate detection and leakage-resistant
   group identity. Never fabricate one group per row to make splitting pass.
5. Feed only normalized records into the existing G33/G56 and registered
   learner paths. Unknown or unsupported content remains rejected or inert;
   it does not become competence.

Batch 1 does not yet claim general language, programming or science learning.
The current learner adapters remain narrow and task-specific.

## Batch 2 — developmental orchestration and launch readiness (G81–G84)

1. Replace the arithmetic-only launch contract with a versioned multi-domain
   curriculum manifest whose stages explicitly map to D0–D5 and to registered
   learner capabilities.
2. Connect provider intake to resumable staged acquisition, candidate
   construction, held-out validation, promotion, replay, consolidation,
   rollback and per-stage metrics. A stage with no implemented learner must
   remain blocked, not be marked complete.
3. Unify Android and desktop/CPU launch controls, durable checkpoints, process
   recovery, run locking, resource budgets, progress/status reports and
   cancellation semantics. Do not rely on GitHub Actions as the always-on
   training host.
4. Produce a reproducible launch profile: pinned source revisions, licences,
   split manifests, seeds, adapter versions, exact command/configuration,
   expected storage, CPU/RAM/time budgets and restart procedure.

Batch 2 must distinguish (a) training machinery ready to run, (b) actual
capabilities acquired and independently evaluated, and (c) production release
qualification. These are separate outcomes.

## Blueprint gaps carried forward

The training framework describes lexical/semantic acquisition, causal and
scientific reasoning, programming procedure learning, cross-domain transfer,
calibration, preference development, alignment, continual learning and
independent qualification. Existing implementation does not yet establish all
of these. In particular, broad raw-language learning, robust semantic
representations, independently verified source answers, executable-but-safe
programming validation, calibrated uncertainty, real multi-domain learner
coverage, full D0–D5 end-to-end execution, independent evaluator provisioning
and target-phone endurance remain open. Batch 1 hardens intake; Batch 2 wires
and qualifies the available mechanisms. Any capability without a registered
learner and held-out evidence remains explicitly unsupported.
