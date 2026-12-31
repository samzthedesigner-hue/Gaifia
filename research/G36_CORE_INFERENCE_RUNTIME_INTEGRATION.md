# G36 — Core inference engines connected to the shared runtime

**Status:** Implemented and regression-verified in G0-G53 run 53012135465: 392 tests passed, with G19-G23 benchmarks and the G27 restart/resume experiment successful.  
**Date:** 2026-12-28

## Implemented

- Added a trusted operation catalog that explicitly registers the existing G1 forward-chaining and G2 semi-naive inference engines.
- Both engines accept the same typed InferenceRequest and return a canonically serializable InferenceSummary.
- The executor passes its shared ResourceBudget into each handler. G1/G2 charge their real logical joins and candidate generation against the same budget used for graph dispatch.
- Input provenance is retained by the runtime, and incomplete inference is explicitly represented inside the inference summary rather than silently presented as a complete closure.
- Tests compare both engines on the same two-hop relational task, check their closure agreement, verify provenance, confirm shared-budget exhaustion, and reject untyped payloads.

## Boundaries

This connects two existing trusted engines; it does not yet register every learner or representation mechanism. The catalog uses a narrow typed relational request, not raw text. The operation graph's COMPLETE status means the handler returned normally; the embedded inference summary separately reports whether the inference itself reached a fixed point. A controller must inspect that field before treating the result as complete knowledge.

G1/G2 still operate over finite positive typed relational facts and rules. This is not natural-language reasoning, general planning, or broad-domain competence.
