# G40 — Deterministic adaptive plan selection and revision

**Status:** Implemented and regression-verified in G0-G53 run 53012135465: 392 tests passed, with G19-G23 benchmarks and the G27 restart/resume experiment successful.

## Purpose

G40 adds a bounded planning substrate over G35's trusted operation registry. It can compare a finite set of caller-supplied operation graphs, reject invalid or unauthorized candidates, estimate declared costs, choose a feasible candidate deterministically, and recommend an untried alternative after an incomplete execution.

## What is implemented

- Candidate plans are explicit G35 `OperationGraph` values. No natural-language parser or plan generator is claimed.
- Each graph is checked against registered operation IDs, exact input names and kinds, earlier-node references, output kind, node bound, and allowed operation effects.
- Cost estimates sum one G35 dispatch step plus each operation's declared step estimate, declared candidate/record estimates, node count and dependency depth.
- Selection is deterministic: lowest declared steps, then candidates, records, node count, depth, and plan ID.
- Remaining step/candidate/record budgets and maximum depth filter candidates before selection.
- After a failed, blocked or deferred result, revision can choose the lowest-cost feasible untried candidate. A completed plan is not replaced.
- Optional persistent strategy observations preserve plan identity, execution status, reason and trace digest. These records are audit data only; one result does not update a policy.

## Safety and boundaries

- G35 remains the only executor. G40 does not call handlers or duplicate execution.
- Only PURE effects are allowed by default. Callers may configure a different allow-list, but G37's controller independently enforces its own safety policy.
- A plan candidate is not authorization. The controller and separate permission boundary remain authoritative.
- Estimates are declared estimates, not measured runtime or guaranteed upper bounds. Actual handler consumption remains governed by G35's shared `ResourceBudget`.
- Wall-time, RAM and I/O are not predicted by this planner.
- Alternatives must be supplied by a trusted host. G40 does not synthesize new operations or executable code.
- Strategy observations do not constitute learning, causal diagnosis, or a validated improvement. No automatic policy promotion occurs.

## Verification

Ten tests cover cost selection, output type, effect rejection, forward-reference rejection, budget filtering, failure-triggered alternative selection, completion handling, deterministic tie-breaking, duplicate identities and append-only outcome recording. The full regression and evidence benchmarks are run by GitHub Actions.
