# G56 — Pinned data governance and three-way split manifests

**Status:** Implemented and verified in GitHub Actions run 410 (435 tests and configured benchmarks passed). No dataset payloads were downloaded and no training was launched.

## Existing foundations reused
G25 already provides conservative metadata/licence assessment, SHA-256 content fingerprints, safety quarantine/rejection, and deterministic group-disjoint train/validation partitioning. G33 provides bounded hash-verified JSONL intake. G56 extends these rather than duplicating them.

## Implemented
- `gaifia/g56_data_governance.py` pins dataset identity, HTTPS source, creator, version, licence identifier/URL, provenance note, and approved content fingerprint.
- Builds a deterministic train/validation/test split manifest, bound to dataset pin and seed.
- Uses source-family groups as indivisible units; groups cannot cross split boundaries.
- Records an explicit experience-ID-to-source-group mapping, allowing downstream learners to verify that each annotation belongs to the exact pinned group and split.
- Requires at least three independent groups and non-empty partitions.
- Rejects wrong-dataset/domain records, malformed or mismatched content fingerprints, duplicate IDs/content, and records beyond the declared bound.
- Produces a canonical SHA-256 manifest digest and a verification method to detect manifest tampering.
- Split assignment uses only source-group identity, seed, and group sizes; it does not inspect labels or outcomes.
- This is governance and partitioning only. It does not convert imported content into learned competence.

## Tests added
Covers deterministic manifests, three-way non-empty partitions, group-disjoint assignments, seed sensitivity, source mismatch, duplicate content, fail-closed licence handling, insufficient independent groups, invalid fractions/budgets, and tamper detection.

## Limitations
- Group quality remains dependent on accurate source-family identifiers; cross-source semantic near-duplicate detection and benchmark registry matching remain future work.
- Licence allowlisting inherits G25's conservative limitations and is not legal advice.
- No external corpus was downloaded or trained.
- Full workflow verification remains pending; no CI pass is claimed.
