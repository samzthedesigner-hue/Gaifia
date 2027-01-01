# G54 — GADM-002: Cognitive Capacity Calibration and Measurement

**Status:** Initial executable measurement framework implemented; the 350M target remains provisional and is not calibrated.

## Research question
How can Gaifia measure resources required to represent, retain, activate, validate and process cognitive structures without equating capacity with neural-network parameters or treating a larger budget as intelligence?

## Operational definition
1. **Observed resource demand** — a multi-dimensional vector of deterministic work, peak working memory, durable storage, bytes read/written, dependency-management work and validation work.
2. **Calibrated capacity-equivalent cost** — a scalar CCU estimate derived from a versioned reference profile. The profile records a positive conversion rate for every resource dimension. The scalar is a reporting projection; the original vector is always retained.
3. **Intelligence evidence** — held-out performance, transfer, calibration, robustness and adaptation. G54 does not infer intelligence from resource use or CCU consumption.

One CCU is defined operationally as one calibrated reference-capacity package under a published profile, not one fact, concept, parameter, byte, CPU instruction or universal hardware-independent physical quantity. A profile must be measured on a declared reference workload and device class. Until such a profile is empirically calibrated, no numeric CCU estimate is valid.

## Measurement model
Record R = (W, M, S, I_r, I_w, D, V), where W is deterministic instrumented work units; M is peak working-memory bytes; S is durable bytes attributable to the structure; I_r and I_w are bytes read and written; D is dependency edges examined or maintained; and V is validation/audit checks performed.

The vector must not be collapsed prematurely. Different workloads can have equal scalar estimates but radically different memory or I/O bottlenecks.

A calibration profile assigns a positive integer rate q_i (micro-CCU per unit) to each dimension. The scalar estimate is CCU_micro = sum(R_i * q_i), and CCU = CCU_micro / 1,000,000. Rates are profile-specific and must be derived from repeatable reference measurements. The profile includes a benchmark revision, device class, calibration evidence identifier and validity status. The calibrated flag is an explicit trusted-profile attestation, not an automatic proof that the evidence is sound; profile publication must include the benchmark results and independent review. The implementation refuses uncalibrated profiles and rejects missing dimensions, negative counters, overflow and mismatched profile versions. It does not ship fabricated conversion rates.

## Capacity is not intelligence
- Capacity describes the amount and shape of resource demand the system can accommodate.
- Developmental activity describes learning, revision, consolidation and reorganisation events over time.
- Intelligence is evaluated independently through sealed held-out task performance, transfer to novel instances, counterexample revision, uncertainty calibration, robustness and resource-normalized comparisons.

An increase in CCU capacity is not evidence of an intelligence improvement. A lower resource cost is not automatically an intelligence improvement either.

## Allocation and recycling rules
G54 introduces a ledger for observed and reserved capacity. Reservations are checked dimension-by-dimension against declared limits; a scalar CCU total cannot hide a memory or I/O overrun. Releases are explicit and idempotency is protected by unique reservation IDs. Recycling is not yet automatic: a future gate must prove that compaction, supersession or removal preserves provenance, dependency integrity, recoverability and held-out competence before released capacity is credited.

## Calibration protocol required before locking 350M
1. Freeze the reference workload suite and instrumentation version.
2. Measure repeated runs on declared CPU/device classes; report median, spread and peak values.
3. Include representation creation, retrieval, dependency traversal, validation, consolidation, correction and restart/reload workloads.
4. Record compute, peak memory, storage, read/write I/O, dependency and validation vectors separately.
5. Fit conversion rates on calibration workloads only; publish the fitted profile and uncertainty.
6. Validate the profile on withheld workloads and a second device class. Reject profiles whose estimates systematically mis-rank or materially underpredict bottleneck costs.
7. Compare alternatives at equal resource vectors and equal calibrated budgets; report intelligence metrics separately.
8. Only then assess whether 350M CCU is a feasible and useful target. It remains a provisional label until this protocol passes.

## Implementation boundary
The executable module gaifia.capacity supplies validated resource vectors, versioned calibration profiles, estimates, and a dimension-wise reservation ledger. It deliberately does not select conversion rates, claim a calibrated 350M target, autonomously expand capacity, or delete/recycle cognitive knowledge.

## Acceptance tests
- Vector dimensions are complete, integer-valued and non-negative.
- Uncalibrated or incomplete profiles cannot produce CCU estimates.
- Conversion is deterministic and uses integer fixed-point arithmetic.
- Capacity reservations cannot exceed any declared resource dimension.
- Duplicate reservations and invalid releases are rejected.
- A release returns the exact vector reserved and cannot be applied twice.
- Scalar CCU reporting never replaces the underlying resource vector.

## Next gate
G55 should establish the reference workload suite and instrumentation adapter, then collect reproducible CPU/memory/storage/I/O measurements. Do not mark the 350M target calibrated until independent held-out workload validation succeeds.