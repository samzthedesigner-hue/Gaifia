# G50 — Compositional Event-Structure Discovery

**Status:** Implemented and regression-verified in G0-G53 run 53012135465 (392 tests passed).

## Research question

Can Gaifia discover reusable structures that jointly preserve who participates, which actions repeat, and in what order events occur—without relying on literal actor or action names?

## Mechanism

G50 takes bounded contiguous event windows. It independently canonicalizes actor identities and action identities by first occurrence, then binds the two role indices at each event position. For example, (Alice, open) → (Bob, work) → (Alice, close) becomes ((0,0),(1,1),(0,2)). A renamed trace with the same participation and action-repetition structure receives the same representation.

This composes three relational cues:
- **Actor continuity:** whether an actor recurs across events.
- **Action identity/repetition:** whether actions repeat or differ.
- **Temporal order:** the ordered event positions and cross-position bindings.

Patterns are mined from training traces only, without reading labels. Support is counted per distinct episode. The frozen vocabulary is applied to training, validation and final-test partitions, then G46 selects on training/validation and evaluates the frozen hypothesis once on a globally identity-disjoint final test. All mining and evaluation remain under explicit resource budgets.

If no recurring structure meets the support threshold, G50 reports that no candidate was found; it does not force an analogy.

## What the tests establish

Synthetic tests verify:
- Renaming actor and action symbols preserves a pattern when relational structure is unchanged.
- Changing actor continuity changes the representation.
- A positive joint structure transfers across renamed validation and final-test traces.
- The pattern vocabulary is training-only.
- Partition overlap and budget exhaustion are rejected or reported.
- No-pattern cases remain unresolved rather than being forced into a match.

## Limitations

This is a fixed representation grammar over supplied structured event records. It does not parse raw text, infer what actors or actions mean, discover arbitrary event operators, infer causal direction, understand intentions, or autonomously collect experiences. Contiguous windows miss non-local dependencies. Canonical role identity is a structural invariant, not semantic role understanding. The labels used by G46 are still caller-supplied.

Passing synthetic tests is not evidence of general intelligence.

## Next research gate

G51 should investigate non-local event dependencies and competing explanations: whether separated events are linked by shared actors, repeated actions, ordering constraints or intervening events. It should test these hypotheses under event insertion, deletion, reordering and symbol renaming, while preserving an explicit abstention option.
