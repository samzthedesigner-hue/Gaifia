# G42 — Cross-Domain Relational Concept Alignment

**Status:** Implemented as a bounded structural proposal mechanism; included in G0-G53 run 53012135465 (392 tests passed). **Scope:** Typed, variable-only relational rules; no claim of semantic equivalence.

## Motivation

G8 selects among existing relational representation families. G9 invents an intermediate relation when rules share an identical prefix. G41 discovers single-feature distinctions from supplied labelled observations. G42 tests whether differently named relational structures in different domains share a reusable abstract form.

## Mechanism

For each domain, G42 builds a canonical signature preserving head arity, ordered body positions and arities, variable identity/sharing, and within-domain type-equivalence patterns. It abstracts away predicate names, context labels, variable spelling, and concrete type names. A proposal is emitted only when at least two distinct domains have exactly matching signatures. Each alignment retains original predicate names and a local-to-abstract type-role mapping.

Body order is preserved; arbitrary graph isomorphism and permutation-invariant alignment are not supported. Literal constants are rejected to avoid misleading matches. Each domain contributes one rule and consumes one candidate from the shared budget.

## Evidence and limitations

The output is a structural analogy proposal, not a semantic assertion. Two domains may share the same topology while the mapped predicates mean different things. G42 cannot prove semantic equivalence, causal relation, or transfer usefulness. It does not rewrite rules, promote concepts, execute procedures, or modify memory. Promotion would require independently held-out entity/task transfer, counterexamples, scope declarations, and comparison against a non-aligned baseline.

## Verification

Tests cover renamed predicates/types across domains, variable-sharing preservation, type-equivalence preservation, body-order sensitivity, duplicate-domain rejection, budget exhaustion, and literal-constant rejection.
