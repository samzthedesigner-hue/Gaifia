# G49 — Symbol-Invariant Temporal Role-Pattern Induction

**Status:** Implemented and regression-verified in G0-G53 run 53012135465 (392 tests passed).

## Research question

Can recurring event structure transfer when action symbols are renamed, without supplying a domain-specific translation dictionary?

## Mechanism

G49 converts each contiguous action window into a canonical equality pattern. The first distinct action in a window becomes role 0, the next unseen action becomes role 1, and so on. Thus `open, close, open` and `lift, carry, lift` both become `(0, 1, 0)`, while `open, close, drop` becomes `(0, 1, 2)`.

Patterns are mined from training episodes only, using support across distinct episodes and bounded length/candidate/step/output budgets. Labels are not read during mining. The frozen pattern vocabulary is applied to all partitions, then G46 selects on training/validation and evaluates the frozen hypothesis once on a globally identity-disjoint final test.

## Evidence boundary

G49 tests transfer of equality/repetition structure across renamed action vocabularies. It does not know that the symbols mean prepare, repeat, verify or anything else. It does not infer semantic event roles, causal relations, non-contiguous grammar, hidden state, goals, or arbitrary abstractions. It can confuse unrelated sequences that share the same equality pattern; this is an explicit limitation of the abstraction.

A synthetic test demonstrates a positive pattern `(0, 1, 0)` transferring across renamed training, validation and final-test action tokens while a negative `(0, 1, 2)` pattern remains distinct. This is evidence for a narrow structural invariant, not broad concept understanding.

## Next research gate

G50 should combine multiple relational cues (actor continuity, action repetition, temporal order and event dependencies) into competing abstract event structures, then test which invariants survive controlled perturbations and cross-task transfer. The system must be allowed to reject ambiguous mappings rather than force an analogy.
