# G57 — Typed curriculum adapter registry

**Status:** Implemented; CI verification pending. No training was launched.

## Implemented
- `gaifia/g57_curriculum_adapters.py` defines typed adapter requests, outputs, specifications and prepared-curriculum records.
- Explicit registry keyed by format ID and schema version; duplicate registrations and unknown formats/versions fail closed.
- Each adapter declares supported domains and an immutable adapter version.
- Built-in `jsonl v1` delegates to G33's bounded, raw-hash-verified intake.
- Normalized experiences flow directly into G56's pinned three-way split manifest.
- Request budgets, output type, experience collection type, and stream digest are validated.
- No dynamic module loading, eval, arbitrary code execution, or training is performed.

## Tests added
Covers the end-to-end JSONL-to-split path, unregistered format/version, duplicate registration, domain mismatch before adapter invocation, and invalid adapter output.

## Boundaries
Only JSONL v1 is registered at present. Other formats require separately reviewed typed adapters and schema-specific tests. The current learner remains narrow; adapter acceptance is not a claim of broad-domain competence.
