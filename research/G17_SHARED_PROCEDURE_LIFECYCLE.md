# G17 — Shared validated-procedure lifecycle across representations

**Status:** Implemented and verified in CI on 2026-12-27.

## Research question

Can Gaifia provide one persistent competence lifecycle for materially different procedure representations while preserving each representation's own semantics, validator and execution rules?

G16 connected arithmetic expression learning to persistent memory. Relational rules already exist in G3–G13 but are not yet promoted through the same persistent lifecycle. G17 tests whether both can share the same lifecycle without flattening them into one unsafe or semantically misleading representation.

## Hypothesis

A common outer contract can manage procedures independently of their internal grammar:

`propose -> validate -> commit -> reload -> execute -> monitor -> suspend/revise`

The outer contract owns identity, provenance, version, evidence references, validation status, resource policy and lifecycle state. A registered domain adapter owns encoding, decoding, semantic validation and bounded execution.

## Candidate shared contract

- Stable procedure ID and version.
- Domain and grammar version.
- Structured program payload (never executable host-language source).
- Input/output or head/body signature.
- Training and validation evidence references.
- Provenance and dependency IDs.
- Validation result and exact test-set identity.
- Resource limits and execution status.
- Lifecycle status: proposed, active, disputed, suspended, retracted, superseded.

The first two adapters should be:
1. G14/G16 bounded arithmetic expressions.
2. G3/G6/G7 typed relational rules.

No dynamic imports, eval, exec, arbitrary plugin code, or silent fallback to a different grammar.

## Experimental design

1. Define the shared record envelope and a strict adapter registry.
2. Route the existing arithmetic G16 promotion and execution through it without changing arithmetic semantics.
3. Add a relational adapter that accepts an induced candidate, checks it against independent held-out facts and positive/negative labels, then persists it only after exact validation.
4. Restart the process/store and execute both procedure types using the same outer API.
5. Suspend or retract a procedure and verify that the common execution API refuses it.
6. Feed malformed payloads, unknown domains, unsupported grammar versions, invalid evidence references and budget exhaustion; fail closed.
7. Compare outputs before and after serialization to ensure representation-preserving round trips.
8. Test that one adapter cannot interpret another adapter's payload.

## Required baselines and controls

- Direct in-memory execution before persistence.
- Persistent round-trip execution.
- A memorization-only baseline for held-out relational entity pairs and arithmetic input pairs.
- Validation leakage tests.
- Exact semantic equivalence before/after persistence.
- Explicit incomplete/failed validation outcomes; no partial promotion.
- Existing G0–G16 regression suite must remain green.

## Pass criteria

G17 passes only if both domains use the same lifecycle API, both survive restart, both preserve exact outputs on held-out cases, and invalid or inactive procedures fail closed. A shared database table alone does not count as integration.

## Boundaries

This does not prove cross-domain concept transfer. It proves, at most, that two distinct procedure grammars can participate in one governed competence lifecycle. The adapters remain distinct; the architecture must not confuse shared lifecycle with shared semantics.

## Architectural consequence

If successful, retain a representation-independent procedure-management contract and representation-specific adapters. If unsuccessful, preserve the separate systems and diagnose which lifecycle operations genuinely cannot be shared.


## Implementation and results (2026-12-27)

Implemented in `gaifia/procedure_lifecycle.py`:

- A representation-independent procedure envelope and common `promote_procedure` / `execute_procedure` API.
- A closed, explicit adapter registry; no dynamic imports or arbitrary plugin loading.
- An arithmetic adapter retaining the G14 expression decoder/evaluator.
- A relational Horn-rule adapter with structured term/atom encoding, rule reconstruction, held-out positive/negative validation, and bounded inference.
- Shared persistent storage through G15, provenance, validation result, grammar version and lifecycle status.
- Execution rejects missing/inactive records, failed validation, unknown domains and unsupported grammar versions.

Tests cover:
- Both arithmetic and relational procedures through the same promotion and execution API.
- Restart persistence and held-out transfer for each representation.
- Retraction refusal, malformed/unknown-domain rejection and validation failure without persistence.

**CI:** GitHub Actions run `52144093794` passed: **97 tests, 0 failures**, 2.646 seconds. The immediately preceding run `52144040116` failed on a malformed test import; corrected in the next commit and the full suite then passed.

### Interpretation

G17 passes its narrow engineering gate: two distinct procedure representations can share one governed persistent lifecycle while retaining separate validators, payload formats and executors.

This does **not** establish that arithmetic and relational learning share a common discovery mechanism, transfer concepts between domains, or constitute general intelligence. The relational validation fixture is controlled and synthetic. Evidence-reference identity, training/validation provenance separation, dependency invalidation, and full lifecycle transitions beyond active/retracted still need strengthening before broad use.

### Next gate

G18 should test whether active inquiry remains useful under noisy, missing and distribution-shifted observations across multiple generated worlds, with random-query, uncertainty and disagreement baselines. This tests whether Gaifia can decide what evidence to seek rather than merely validate supplied evidence.
