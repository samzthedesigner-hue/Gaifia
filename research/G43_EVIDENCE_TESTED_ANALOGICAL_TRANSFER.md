# G43 — Evidence-Tested Analogical Relational Transfer

**Status:** Implemented as a bounded rule-projection and held-out validation mechanism; included in G0-G53 run 53012135465 (392 tests passed). **Scope:** Variable-only relational rules and caller-designated target-domain cases.

## Motivation

G42 detects a shared structural pattern across domains but deliberately stops at a structural analogy proposal. G43 tests the next necessary question: can a rule learned in one domain be projected into another domain using the target domain's predicate and type-role mapping, and does that projected rule correctly predict new target cases?

## Mechanism

G43:
1. Requires a complete G42 alignment containing distinct source and target domains.
2. Verifies that the supplied source rule matches its recorded alignment and canonical structural signature.
3. Reconstructs the source rule using target-domain predicate names and the target domain's concrete types for the corresponding abstract type roles.
4. Evaluates the projected rule independently against each caller-designated target case using the existing bounded G1 inference engine.
5. Requires both positive and negative target cases. Reports false-positive and false-negative case IDs explicitly.
6. Treats inference budget exhaustion as incomplete, never as a failed or successful validation.

Target labels are excluded from the inference input to prevent direct label leakage. Each case is evaluated separately so facts from one case cannot satisfy another case's rule body.

## Evidence boundary

A successful result establishes only that the projected rule matched the supplied target cases. It does not establish that the cases are independently sampled, representative, correctly labelled, or causally meaningful; the caller must preserve and attest to that provenance. G43 does not autonomously discover raw-language concepts, generate target facts, rewrite source memory, or promote the projected rule into persistent knowledge. Projection is currently limited to variable-only rules and preserves G42's ordered body structure.

## Verification

Tests cover successful positive/negative transfer, false-positive reporting, positive/negative class requirements, duplicate case rejection, source-alignment mismatch, target-label leakage, budget exhaustion, and context isolation.
