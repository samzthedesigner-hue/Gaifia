# G35 — Unified Cognitive Operation Runtime

**Status:** Implemented as a bounded deterministic execution contract; CI verification pending.  
**Date:** 2026-12-28

## Purpose

Gaifia has several useful computation and learning mechanisms, but they are called through separate APIs. There is not yet one inspectable contract for composing computations, passing intermediate results, accounting for costs, stopping safely, and recording what happened. G35 establishes that shared execution boundary.

## Implemented

- Typed values carry a declared kind and source lineage.
- An operation declares identity/version, family, named input kinds, output kind, estimated steps/candidates/records, and effect class.
- A graph is an ordered DAG. Nodes consume literal typed values or outputs from earlier nodes. Forward references, missing operations, wrong input names, and kind mismatches are rejected.
- The host explicitly registers every trusted handler. The graph cannot import, evaluate, or execute generated Python, shell, or arbitrary code.
- One executor runs each node, charges dispatch overhead, and passes the same ResourceBudget into the trusted handler so actual search steps, candidates and records can be charged by the computation itself. Declared costs remain estimates for scheduling/telemetry, not fake measured consumption. Provenance is preserved and a deterministic trace digest is emitted.
- Budget exhaustion returns DEFERRED; handler/contract failures return FAILED; unauthorized effects return BLOCKED. The graph stops on any such outcome.
- Pure computation is the default permission. Local-state and external effects require an explicit ExecutionPolicy supplied by a separate host authorization boundary.
- Replaying identical operations and inputs yields the same trace digest. Runtime timing is excluded from that digest.

## Important limitations

This is an execution contract, not yet the complete cognitive controller. It does not parse natural language, invent plans, learn new handlers, choose operations autonomously, or connect all existing G1–G34 mechanisms to the registry. Operation cost declarations are estimates for scheduling; handlers must charge actual logical steps/candidates/records against the shared budget. Actual CPU time, RAM, I/O and energy are not measured or enforced here. Handlers are trusted host code and must themselves obey the contract. The executor is sequential; parallel scheduling and learned policies are not included.

The next integration step is to register existing trusted primitives such as G1 inference and G2 semi-naive inference as operations and compare equivalent plans under identical budgets. Then add measured resource instrumentation and a transparent baseline controller. G35 alone does not supply general reasoning or autonomous planning.
