# G9 — Reusable intermediate relation invention

**Status:** Initial bounded prototype committed and verified in GitHub Actions.  
**Date:** 2026-12-27

## Research question

Can Gaifia invent a reusable intermediate relation by detecting repeated relational structure across independently acquired procedures, rather than merely choosing between existing chain and graph grammars?

## Method

G9 accepts at least two candidate rules for distinct target predicates. It searches for the longest common proper body prefix whose variables form a single external start and one boundary variable shared with each remaining suffix.

When found, it:
1. Creates a deterministic, typed binary predicate name derived from the common prefix structure.
2. Defines that predicate using the shared prefix as its body.
3. Rewrites each original target rule to call the invented predicate followed by that rule's original suffix.
4. Returns the definition and rewritten rules as proposals; it does not install them in persistent memory.

The common-prefix search is bounded by the shared candidate budget. Incomplete search returns no invention.

## Tests

- T131: learn two distinct target procedures, invent one shared intermediate relation, and reuse it in both.
- T132: apply the invented definition and rewritten rules to disjoint held-out entities; verify both target relations and exact predictions.
- T133: repeat the mechanism in a second typed task family with different predicate and entity types.
- T134: unrelated rule prefixes do not force an invention.
- T135: budget exhaustion is explicit and returns no partial invention.

**Verified:** GitHub Actions run 52124677384 passed all 55 repository tests across G0–G9; the test step completed in 0.782 seconds. An earlier run before the workflow rename also passed all 55 tests (run 52124652068).

## Interpretation

This is a first, deliberately narrow form of relational abstraction: common-subexpression factoring across multiple learned chain rules. It demonstrates that Gaifia can name and define a reusable intermediate relation from repeated structure, then use it in more than one procedure.

It does **not** establish unconstrained concept invention. The input procedures already contain the common structure, and G9 only searches ordered chain prefixes with a single shared boundary. It does not invent arbitrary predicates from raw observations, discover latent dimensions, infer causal concepts, or invent a new representation grammar.

## Risks and limitations

- Requires at least two candidate rules for distinct targets.
- Only a common ordered proper prefix is considered; internal subgraphs and non-prefix common structures are not searched.
- The generated name is structural and opaque; semantic naming is not attempted.
- The invention is a proposal and must be validated before promotion.
- Tests use deterministic synthetic domains and do not establish robustness to noisy or incomplete evidence.
- Total description length can increase if the invented relation is used only once; reuse is the intended benefit.
- No persistent provenance, checkpointing, revision, or rollback exists yet.

## Next experiments

1. Compare factored versus unfactored inference work across repeated uses, including definition overhead.
2. Discover common substructures that are not prefixes.
3. Test counterexamples that invalidate an invented relation and revise or split it safely.
4. Explore invention from observations rather than pre-induced candidate rules.
