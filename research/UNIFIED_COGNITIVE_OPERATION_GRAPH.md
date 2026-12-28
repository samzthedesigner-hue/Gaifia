# Unified Cognitive Operation Graph — Initial Executor Contract

Date: 2026-12-28

## Purpose
Gaifia already has bounded inference, arithmetic evaluators, inquiry routines,
and validated stored procedures. They are useful but invoked through separate
module-specific paths. This introduces a shared execution contract so a future
controller can compose trusted operations without generating arbitrary code or
silently gaining authority.

## Implemented
- Explicit closed operation registry; no dynamic imports or runtime code generation.
- Versioned operation identity and family.
- Declared input/output ports with primitive JSON-compatible types.
- Literal inputs and references to earlier operation outputs.
- Explicit and inferred dependency edges; stable topological execution.
- Whole-graph validation for duplicate IDs, missing dependencies, cycles,
  unknown output ports and incompatible declared types before handlers run.
- Estimated step/candidate/record costs reserved against the existing budget;
  handlers share that budget and may consume more.
- Precondition and postcondition hooks. Failed conditions are contradictions.
- Per-operation trace with input/output digests, version, family, status,
  estimate and measured budget deltas.
- Fail-closed outcomes for handler errors and invalid output contracts.
- External effects excluded: only explicitly registered pure operations are
  accepted. This is not yet connected to learner adapters or natural-language
  intent parsing.

## Limitations
1. Port types are coarse JSON-level types, not a semantic type system.
2. Estimates are reservations, not hard upper bounds. Handlers must consume
   the shared budget; the executor cannot prove that they do.
3. Determinism depends on registered handlers being deterministic and pure.
   The registry cannot prove purity.
4. RAM and I/O budgets are not enforced.
5. Execution is synchronous and in-memory. Durable graph checkpoints,
   cancellation tokens, parallel scheduling and learned operation selection
   are not implemented.
6. Existing arithmetic/relational learning cycles are not yet exposed as
   graph operations; this requires explicit typed adapters and transactional
   semantics.
7. G34 produces typed candidate frames but does not parse natural language.
   No automatic task-to-graph planner exists.

## Acceptance tests
Dependency ordering, stable independent-node ordering, cycle and reference
validation before execution, literal typing, budget deferral before handler
invocation, contradiction reporting, invalid outputs and rejection of
effectful registrations.
