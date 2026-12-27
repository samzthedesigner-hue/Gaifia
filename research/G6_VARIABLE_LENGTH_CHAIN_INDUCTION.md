# G6 — Bounded Variable-Length Relational Chain Induction

**Status:** Implemented; four new G6 tests and the full 42-test repository suite passed in GitHub Actions run 26 (2026-12-27).

## Research question

Can Gaifia extend beyond G3's fixed two-link grammar and acquire a three-link relational procedure from labelled examples, then apply it to disjoint entities without receiving the target labels?

## Implementation

New module: `gaifia/chain_induction.py`.

- Searches typed binary relation sequences with body lengths bounded by caller-supplied minimum and maximum.
- Enumerates relation identities and both argument orientations at every link.
- Requires adjacent link types to unify and endpoints to match the target predicate's types.
- Constructs a linear chain over shared variables; no grandparent, kinship, routing, or domain-specific pattern is hard-coded.
- Scores candidates against positive and negative target examples using the existing G1 inference engine.
- Shares one explicit candidate/step/time budget across search and inference.
- Returns an explicit incomplete result on budget exhaustion.
- Sorts exact candidates by negative coverage, missed positives, then body length; therefore a shorter exact candidate outranks a longer exact candidate.
- Candidate rules remain proposals; no automatic promotion or persistent learning is performed.
- G3's existing API and fixed two-link behaviour remain unchanged.

## Tests

Four new tests in `tests/test_g6_chain_induction.py`:

1. **Three-link acquisition and transfer:** two independent task families; training and held-out entity IDs are disjoint; candidate is induced only from training examples and then exactly reproduces held-out labels.
2. **G3 grammar boundary:** the fixed two-link G3 learner cannot fit the three-link training target.
3. **Complexity preference:** when a two-link shortcut explains all labels exactly, G6 ranks a two-link candidate ahead of longer exact candidates.
4. **Budget exhaustion:** a zero-candidate budget returns `complete=False` with a stop reason.

GitHub Actions run 26 (ID 52115214978), commit `6d842dcd10f65010d90f56ad764eacea2393601d`, ran **42 tests** and ended with **OK**. The log records all four G6 tests passing.

## Interpretation

This is evidence that the generalized chain candidate generator can distinguish a three-link target from the previous two-link-only hypothesis space and transfer the induced chain to new entity identities in two controlled synthetic task families. It also demonstrates a simple minimum-body-length preference and explicit budget stopping.

## Limitations

- The hypothesis space is still a linear chain of typed binary relations, not arbitrary relational logic or general program synthesis.
- It does not discover the general notion of a chain from scratch; the chain grammar is built into the candidate generator.
- No branching bodies, repeated variables beyond adjacent chain sharing, recursion, negation, arithmetic, noisy labels, missing data, natural-language instruction, or causal discovery.
- The two families are deterministic synthetic curricula, not external datasets or real-world benchmarks.
- Candidate evaluation repeatedly invokes the full inference engine; no indexed joins, search pruning from counterexamples, peak memory profile, or hardware scaling benchmark yet.
- The shortest-exact preference is a ranking rule, not proof that the shortest hypothesis is true.
- No durable evidence store, checkpointing, or automatic competence promotion.

G6 should therefore be described as a successful bounded grammar expansion and transfer test—not general intelligence.
