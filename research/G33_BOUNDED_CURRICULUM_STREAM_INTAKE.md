# G33 — Bounded curriculum stream intake

G33 closes one concrete pre-training gap between G25 metadata assessment and the learner: safe, bounded ingestion of a versioned JSONL experience stream.

## Implemented
- Requires an eligible G25 dataset metadata decision.
- Verifies the exact raw stream SHA-256 against the approved dataset fingerprint before returning accepted rows.
- Streams line-by-line under maximum line-byte, total-byte and record limits.
- Requires a strict schema, explicit per-record safety review, and a false personal-data flag.
- Rejects malformed UTF-8/JSON, invalid fields, duplicate IDs and duplicate normalized content.
- Preserves optional source locators on the resulting Experience records.
- Leaves group-disjoint train/validation splitting to the existing G25 splitter.

## Important boundary
This is an ingestion adapter, not a dataset discovery/download service, privacy detector, semantic parser, or learner. The safety flags are review attestations, not automatic PII detection. The stream hash proves byte identity, not legality, quality, truth or usefulness. Imported text is not learned competence.

## Verification
GitHub Actions run 52321057991 completed successfully: 181 tests passed, 0 failed; G19–G23 benchmark steps and the bounded G27 session experiment also passed.
