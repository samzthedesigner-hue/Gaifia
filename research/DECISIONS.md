# Decision Log

## 2026-12-26 — Initial project direction

### D1. Use the newest empty repository
**Decision:** Use `samzthedesigner-hue/Gaifia`, private, default branch `main`.  
**Reason:** It is the newest repository in the user's personal repository list by repository ID and was empty before the research bootstrap.  
**Impact:** No existing application or unrelated source code is overwritten.

### D2. No pretrained model dependency
**Decision:** The core intelligence must not depend on downloading, bundling, or calling a pretrained language model or external LLM API.  
**Reason:** The project is intended to develop its own computational and learning mechanisms and must be viable on consumer hardware.

### D3. Non-neural core, with honest limits
**Decision:** Investigate a symbolic/cognitive, resource-bounded architecture.  
**Reason:** It aligns with the user's constraints and existing research provides useful mechanisms.  
**Caveat:** This is not evidence that non-neural methods can match frontier language models.

### D4. Learning must change competence
**Decision:** A fact or document being stored does not count as a successful learning result.  
**Acceptance:** The system must use acquired information in held-out applications, or turn successful problem-solving into validated reusable procedures.

### D5. Procedure learning is constrained and reversible
**Decision:** The system may propose new procedures in a restricted DSL; it may not rewrite its runtime or execute arbitrary generated host-language code.  
**Reason:** New reasoning methods must be testable, bounded, inspectable, and reversible.

### D6. English first, but language coverage claims must be explicit
**Decision:** Start with a limited compositional English subset and expand through measured stages.  
**Reason:** Broad natural-language understanding without pretrained models is a major unsolved engineering risk.

### D7. GitHub Actions for reproducible CPU tests
**Decision:** Add CI when P0 implementation exists.  
**Reason:** A workflow with no tests would create a false impression of validation. Use hosted CPU runners for deterministic unit tests and benchmarks; profile actual phone/laptop hardware separately.

### D8. Report evidence honestly
**Decision:** Distinguish published research, design proposals, hypotheses, and measured results in all project documents.  
**Reason:** No test results or capability claims may be fabricated.

## Open decisions

- Implementation language and storage format.
- Exact formal semantics and uncertainty calculus.
- Restricted procedure DSL and sandbox.
- English grammar/semantic representation.
- Numeric CPU/memory budgets after first benchmark.
- Minimum evidence threshold for promoting knowledge/procedures.
- Whether any bounded external lexical resources are acceptable; no external AI model is acceptable as the core.
