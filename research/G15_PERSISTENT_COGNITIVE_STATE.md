# G15 — Persistent cognitive state, integrity and rollback

**Status:** Implemented and verified in GitHub Actions run 52141379972; all 87 repository tests passed, including six G15 tests. Test step: 1.401 seconds.

## Research question

Can Gaifia preserve provenance-bearing cognitive records across process restarts and safely restore an earlier validated state without accepting corrupted or dependency-invalid data?

## Mechanism under test

A file-backed wrapper around the G0 typed cognitive store:
- deterministic JSON snapshots with a schema version and SHA-256 integrity digest;
- reconstruction of provenance, status, version and dependency links;
- topological loading so record ordering does not affect dependency restoration;
- staged mutations in a cloned store;
- temporary-file write, flush/fsync and atomic replacement before the staged state becomes active;
- explicit restore from a previously captured snapshot;
- rejection of corrupted snapshots, unsupported schema versions and missing/cyclic dependencies.

## Tests

- Reopen the store and verify records, provenance, dependency links, status and version.
- Restore a previous snapshot after a later status change.
- Reject a payload changed without updating the digest.
- Verify failed dependency additions do not mutate in-memory or on-disk state.
- Verify invalid restore leaves current state unchanged.
- Verify dependency loading works even when lexical record order differs from dependency order.

## Boundaries

This is not yet a complete memory architecture:
- no episodic/semantic/procedural memory organization;
- no automatic dependency invalidation or belief-revision policy;
- no append-only audit history, multi-process locking, encryption, compaction or crash-injection test;
- no transactional multi-file storage or database backend;
- no mobile storage/latency benchmark.

A SHA-256 digest detects accidental or unsophisticated modification; it is not authentication against an attacker who can rewrite both content and digest. Sensitive memory would require access controls and authenticated integrity.

## Architectural implication

If verified, this provides a small persistence primitive for later shared cognitive state. It does not prove that Gaifia can consolidate, forget or revise knowledge correctly; those require separate experiments built on this storage boundary.


## Verified result

The G0–G15 full regression passed 87/87 tests in GitHub Actions run 52141379972. The six G15 tests verified persistence across reopening, provenance/dependency/status/version restoration, rollback from a captured snapshot, digest-corruption rejection, no mutation after failed dependency insertion, invalid-restore safety, and dependency-order-independent reload.
