# G32 — Branching relational learning lifecycle

G32 connects the existing bounded G7 connected-body-graph inducer to the durable experience → induction → held-out validation → procedure promotion → restart replay lifecycle.

## Implemented
- A typed `BranchingRelationalLearningEpisode` carries background facts, positive/negative labels, provenance, graph-size and variable-count limits.
- The learner rejects duplicate/overlapping labels, train/validation entity leakage, target-predicate fact leakage, and changed resume payloads.
- G7 search runs under explicit candidate, step and wall-time budgets. Incomplete search is deferred, never promoted.
- Candidate selection uses the unique smallest acceptable connected graph; ties are rejected as ambiguous.
- The selected rule is checked against disjoint held-out entities, persisted through the shared relational procedure adapter, reopened from disk and replayed.
- The G27 session journal now dispatches branching relational episodes alongside arithmetic, n-ary expressions and linear relational chains.

## Verification
The regression workflow now includes G32 tests. CI result is pending until the GitHub Actions run completes.

## Limits
This remains bounded typed relational induction over supplied symbolic facts. It does not ingest raw corpora, understand natural language, discover arbitrary predicates, or constitute general intelligence. Branching candidate enumeration is combinatorial and must remain explicitly budgeted.
