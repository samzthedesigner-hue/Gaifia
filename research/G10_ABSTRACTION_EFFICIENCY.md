# G10 — Measuring the computational value of abstraction

**Status:** Implemented and verified in GitHub Actions run 52125119921; all 59 repository tests passed (test step: 1.483 seconds).

## Question

Does a reusable intermediate relation reduce actual inference work when several procedures share the same relational substructure, without changing the conclusions?

G9 demonstrated that Gaifia can factor a common ordered prefix from multiple learned chain rules. That is not automatically useful: introducing an intermediate predicate adds a definition and another inference stage. G10 measures the trade-off instead of assuming abstraction is beneficial.

## Method

- Construct one typed relational workload with a shared two-link prefix and multiple distinct suffix predicates.
- Baseline: execute the original target procedures independently.
- Factored condition: execute one invented intermediate-relation definition, followed by all rewritten target procedures.
- Give both conditions identical input facts and equal independent resource budgets.
- Compare complete derived fact sets for exact semantic equivalence.
- Count deterministic join attempts using the existing inference budget's step counter.
- Repeat with different numbers of procedures to test whether reuse scales.

## Metrics

- Closure equivalence (required).
- Baseline and factored join-attempt counts.
- Absolute and fractional step savings.
- Number of procedures reusing the abstraction.
- Completion status and explicit stop reason.

This is a deterministic operation-count experiment, not a wall-clock speed or memory benchmark. It measures the current evaluator and this specific common-prefix grammar.

## Acceptance criteria

1. Both evaluations complete.
2. Both produce exactly the same closure.
3. Factoring reduces join attempts in the six-procedure workload.
4. Increasing the number of procedures increases absolute saved work.
5. Budget exhaustion never produces a claimed efficiency win.

## Limitations

- Synthetic, clean, typed relational data.
- Shared structure is deliberately present and is an ordered prefix.
- Does not yet discover non-prefix subgraphs or abstractions directly from raw observations.
- Does not measure memory, persistent storage, energy, or mobile-device latency.
- A workload with little reuse may not benefit; G10 does not claim abstraction always improves efficiency.
- No abstraction is automatically promoted into durable competence.

## Next experiments

1. Search for repeated non-prefix connected subgraphs and compare against the same baseline.
2. Discover candidate substructures directly from observations, not only previously induced rules.
3. Add noisy, missing, and counterexample-bearing observations.
4. Measure memory and wall time on ordinary CPU hardware after semantic equivalence is established.
\n\n## Verified result\n\nThe six-procedure workload preserved the baseline closure and reduced deterministic join attempts. The eight-procedure workload saved more absolute join attempts than the two-procedure workload. The no-sharing case and zero-budget case did not report a win. Exact counts are recorded in the CI job log; this result is specific to the generated workload and current evaluator.\n