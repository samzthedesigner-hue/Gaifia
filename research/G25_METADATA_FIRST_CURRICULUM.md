# G25 — Metadata-first curriculum and experience intake

**Date:** 2026-12-28  
**Status:** Bounded intake and split prototype implemented; no external corpus downloaded.

## Research findings

Dataset discovery and ingestion are separate from competence acquisition. Provenance and licence labels cannot be trusted merely because an aggregator displays them: Longpre et al., *A large-scale audit of dataset licensing and attribution in AI*, Nature Machine Intelligence, published 30 August 2024, audited 1,858 datasets and reported extensive missing and misclassified licences. Therefore the automated intake policy fails closed on unknown licences and retains source, creator, version, URL and provenance notes. See https://www.nature.com/articles/s42256-024-00878-8.

Benchmark contamination and duplicated examples can inflate evaluation. A 2025 ICML study explicitly examines benchmark contamination and overfitting: https://proceedings.mlr.press/v267/bordt25a.html. G25 therefore uses stable content fingerprints and group-disjoint splits. Group IDs should represent the strongest available dependency boundary: repository family for software evolution, source work/author family for texts, problem family for exercises, and related release lineage for versioned artifacts.

## Implemented

- `gaifia/g25_curriculum.py`: domain taxonomy spanning programming/software engineering, mathematics/formal sciences, natural sciences, languages, humanities, social sciences, health knowledge, practical and creative skills.
- Metadata eligibility requires explicit HTTPS source and licence URLs, creator, version, provenance note, quality threshold, record count and SHA-256 dataset fingerprint.
- Conservative automated licence allowlist. Unknown/missing licence, benchmark contamination, personal data and executable payloads are rejected; incomplete safety review is quarantined.
- Catalog-wide duplicate corpus fingerprint rejection.
- Deterministic, group-disjoint experience partitioning, normalized content duplicate detection, fingerprint verification and record budget.
- Crucially, metadata acceptance creates no cognitive record, procedure or learned competence. The intake API is not the G24 learning cycle.

## Adverse tests

Tests cover unknown licence, missing safety review, contamination, privacy, executable payloads, duplicate corpus fingerprints, duplicate content, fingerprint mismatch, group leakage, deterministic split, insufficient/invalid split parameters, budget exhaustion, and the explicit no-learning boundary.

## Limitations / next work

1. No network discovery or dataset download was performed. Source adapters must first fetch metadata only, enforce byte/time limits, and preserve immutable manifests.
2. SPDX identifiers are a conservative local allowlist, not legal advice or a complete licence compatibility engine. Dataset-level and artifact-level licences can differ; human review is needed for exceptions and mixed licences.
3. Quality score is supplied metadata, not an independently validated quality model. Next gate must compute reproducible structural quality diagnostics and require source-specific evidence.
4. Personal-data detection is not implemented; such datasets are rejected pending a privacy review path.
5. Group split safety depends on correct group identifiers. Cross-source near-duplicate detection and benchmark registry matching remain future work.
6. No broad-domain learner exists. G24's arithmetic learner cannot learn programming, science or language from these records. A dataset becoming eligible is not a training success.
7. The first useful training corpus should be small, licensed, curated, with paired software evolution traces (issue, failing test, patch, passing test, explanation) and a held-out repository-family split. Only after a domain-specific learner exists should G25 feed G24-like validation/promotion transactions.

## Verification target

G25 is included in the full deterministic test suite. A passing Actions run is required before claiming the gate verified.
