# G37 — Deterministic Cognitive Control and Episodic Memory

Date: 2026-12-28
Status: Implemented and regression-verified in G0-G53 run 53012135465: 392 tests passed, with G19-G23 benchmarks and the G27 restart/resume experiment successful.

## Purpose

G35 provides a shared operation runtime and G36 connects existing relational
inference engines to it. G34 provides a typed intent contract but does not
parse natural language. G37 connects these boundaries into one conservative
control cycle and persists the result as an episode.

## Implemented contract

1. Accept a G34 intent resolution and a trusted, host-constructed G35 graph.
2. Clarification and abstention outcomes do not execute a graph.
3. Unknown task families abstain.
4. ACT tasks are blocked because no action-authorization service exists.
5. Statements, suggestions and quoted content do not trigger execution.
6. Even if an intent candidate proposes external permission, the controller
   independently enables only PURE operations.
7. The controller enforces a maximum graph-node count.
8. G35 receives one shared resource budget; deferred, failed and blocked
   outcomes remain explicit. The episode records budget limits and actual
   logical step/candidate/record consumption plus elapsed wall time.
9. Each attempt is stored as a provenance-bearing cognitive_episode in the
   existing atomic persistent store. The record includes intent metadata,
   graph/input/output digests, operation trace, status and reason. Raw source
   text and full input payloads are not copied into the episode record.
10. Repeated task IDs with identical requests are idempotently replayed from
    memory without executing again. Reusing an ID for a different request
    is rejected.
11. A handler can return a partial domain result while the outer graph
    dispatch itself completes. G37 checks domain-level completeness and marks
    such tasks DEFERRED rather than reporting success.
12. Episodic recall can filter by task family. This is retrieval of recorded
    experience, not semantic consolidation or proof of learning.

## Limitations

- No natural-language parser or intent-candidate generator.
- No autonomous plan invention or operation selection; a trusted host supplies
  the graph.
- No file, network, account, device or other external-action authorization.
- No consolidation of episodes into general semantic knowledge.
- No learned controller policy or adaptation from execution history.
- No claim of broad intelligence or general task competence.

## Acceptance tests

Execution through G36's registered inference primitive; clarification and
abstention gates; action and quoted-content blocking; pure-only execution;
graph-size deferral; persistent episode recovery; family-filtered episodic
recall; idempotent replay; task-ID collision rejection; budget-deferral
journaling, partial-result deferral, and actual resource accounting.
