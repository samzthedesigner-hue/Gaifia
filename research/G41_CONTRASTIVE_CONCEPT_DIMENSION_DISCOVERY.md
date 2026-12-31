# G41 — Contrastive Concept-Dimension Discovery

**Status:** Implemented and regression-verified in G0-G53 run 53012135465: 392 tests passed, with G19-G23 benchmarks and the G27 restart/resume experiment successful.  
**Scope:** Structured, explicitly labelled observations only. This is not raw-language concept learning.

## Motivation

The existing representation work (G8/G9) selects between known relational forms and invents a narrow intermediate relation from shared structure. G41 adds a complementary mechanism: discover a simple explicit feature distinction that separates a target concept from contrast cases, then test that distinction on entity-disjoint held-out observations.

The aim is not to add another fixed concept catalogue. It is to test whether an explicit typed dimension already present in observations can explain a distinction that a coarse category would otherwise miss.

## Input contract

Each observation contains:
- a unique entity ID;
- a boolean target-concept label;
- a non-empty map of named features to scalar values (string, integer, float, or boolean).

Every observation must expose the same feature names and consistent value types. Both training and held-out partitions must contain positive and negative examples. Entity IDs must be unique and disjoint across partitions. Non-finite numeric values are rejected.

This is a deliberately narrow input contract. The system does not infer feature values from prose, images, or sensor streams.

## Search

G41 enumerates deterministic single-feature conditions:
- categorical or boolean equality (feature equals value);
- numeric lower-bound (feature greater than or equal to threshold);
- numeric upper-bound (feature less than threshold).

Numeric thresholds are midpoints between adjacent distinct training values. Each candidate consumes an explicit candidate budget; each evaluated condition consumes a step. Search exhaustion and output truncation are reported as incomplete, never as a completed negative result.

A candidate is considered only if it perfectly separates the training partition. It is then evaluated against the held-out partition. Only conditions with zero held-out false positives and false negatives are returned as hypotheses. Training-perfect conditions that fail held-out evaluation are retained in the rejected list with their error entity IDs.

## Evidence and determinism

Each hypothesis preserves:
- the typed feature condition;
- positive and negative training entity IDs;
- positive and negative held-out entity IDs;
- held-out false-positive and false-negative IDs;
- canonical digests of both supplied partitions.

Candidates are deterministically ordered. No random split is generated internally; the caller must provide the held-out partition and ensure it represents the intended generalization test.

## Safety and status

G41 returns proposals only. It does not promote a dimension into semantic memory, rewrite existing concepts, or alter prior episodes. A successful held-out split is evidence of separation on the supplied sample, not proof of a universal definition or causal relevance.

## Known limitations

- Only one-feature conditions are searched; interactions and multi-dimensional regions are not yet represented.
- Conditions are axis-aligned equality or numeric threshold tests, not arbitrary functions.
- Perfect held-out separation can still be accidental when the held-out set is small or unrepresentative.
- The input labels and feature values are supplied by an upstream process; G41 does not establish that they are true or correctly extracted.
- No natural-language parser or automatic feature extraction exists.
- A future promotion gate must require broader independently sourced evidence, counterexamples, scope declarations, regression checks, and safe retraction.

## Verification

Tests cover categorical discovery, numeric thresholds for integer and floating-point values, held-out rejection, disjoint entity enforcement, class coverage, feature-type consistency, budget exhaustion, incomplete output limits, and reuse across different typed domains.
