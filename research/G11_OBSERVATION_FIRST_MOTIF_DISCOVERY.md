# G11 — Observation-first recurring relational motif discovery

**Status:** Implemented and verified in GitHub Actions run 52125630495; all 63 repository tests passed (test step: 2.505 seconds).

## Research question

Can Gaifia propose a useful intermediate relational abstraction directly from observations, without receiving previously induced target rules or a task-specific target predicate?

## Initial bounded method

The first gate mines repeated typed, directed two-edge paths in ground binary observations. It canonicalizes relation identity, argument orientation, context, and endpoint/intermediate types. Support is measured by distinct ordered endpoint pairs. A candidate must reach a configurable minimum support before it is proposed as a new intermediate predicate.

The miner does not use target labels, target names, pre-existing learned rules, or domain-specific predicate names. It emits an ordinary typed Horn definition that can be evaluated by the existing inference engine.

## Safeguards

- Ground binary observations only.
- Contexts are kept separate.
- Type and argument orientation are preserved.
- Minimum support is explicit.
- Candidate and step budgets are enforced.
- Budget exhaustion returns no partial proposals.
- Proposals are not automatically promoted into trusted knowledge.

## Tests

1. Discover a repeated motif from observations with opaque predicate names.
2. Apply the invented relation definition to disjoint new entities.
3. Reject patterns below the support threshold.
4. Return no partial proposals after budget exhaustion.

## Limitations

- Only two-edge directed paths; no branches, cycles, longer motifs, or arbitrary graph substructures.
- Frequency is not semantic usefulness, truth, causation, or explanatory value.
- No negative/contrastive evidence or anti-motif discrimination yet.
- Pairwise enumeration is quadratic in the number of observations and needs stronger indexing for scale.
- This first gate proposes abstractions but does not automatically learn how to use them in goals or downstream procedures.
- Synthetic evidence only; no natural-language grounding or general intelligence claim.

## Next steps

Add contrastive evaluation to distinguish recurring but irrelevant patterns from task-useful abstractions, then generalize motif shape and test noisy/missing observations.


## Verified result

The observation-first tests passed: opaque relation names were sufficient to discover repeated typed paths; the resulting definition applied to disjoint new entities; rare motifs were rejected; and zero candidate budget returned no partial proposals. This is evidence only for the bounded two-edge motif grammar.
