# G34 — Typed task-intent frame contract

## Purpose

G34 introduces a typed internal contract between a future meaning interpreter
and Gaifia's cognitive controller. It does **not** implement natural-language
understanding. Candidate interpretations are supplied by an upstream component
or structured teaching data; G34 validates, ranks and conservatively resolves
them.

## Frame contents

Each candidate records:
- speech act: question, command, request, suggestion, statement or quoted content;
- task family and desired outcome;
- explicit constraints and context references;
- source evidence spans;
- confidence plus an auditable confidence basis;
- proposed permission scope and unresolved ambiguity notes.

The selected frame retains alternatives and a digest of the exact source text.

## Conservative resolution

Resolution abstains below a confidence threshold. Close candidates that differ
materially in speech act, task family, outcome or proposed permission require
clarification. Evidence spans must lie within the source text. Duplicate IDs
and malformed confidence/evidence are rejected.

Crucially, interpretation never grants execution permission. Every resolved
frame has `permission_granted=none`. A separate policy/authorization service
must decide whether an action is permitted. A question, suggestion, statement
or quoted instruction is not authorization to perform a side effect.

## Current limitations

- No natural-language parser, semantic model, dialogue-state tracker or
  confidence calibration exists.
- Confidence is supplied by the candidate producer and is not independently
  calibrated by G34.
- Evidence spans prove location only, not that an interpretation is correct.
- No tool execution is connected to this frame.
- The resolver is a safety-oriented contract, not a claim of understanding.

## Verification

The G34 tests cover resolved candidates, close conflicting interpretations,
low-confidence abstention, unresolved ambiguity, evidence bounds, duplicate
IDs and empty input. Full CI must pass before this capability is treated as
integrated.


## Verification result

GitHub Actions run [52321888033](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52321888033) passed the complete regression: **189 tests, 0 failures**. The G34 test cases were confirmed in the job log. G19–G23 benchmark steps and the bounded G27 session experiment also completed successfully.
