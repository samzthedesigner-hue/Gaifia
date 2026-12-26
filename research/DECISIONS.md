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


## 2026-12-26 — Deep research phase 1 decisions

### D9. Protected kernel plus developmental competence layer
**Decision:** Keep a small trusted computational substrate protected; allow acquired concepts, constructions, procedures, and meta-procedures to grow and reorganize.  
**Reason:** This permits capability development without allowing unvalidated self-modification of the runtime.

### D10. Four learnable knowledge classes
**Decision:** Track declarative, lexical/constructional, procedural, and meta-procedural learning separately.  
**Reason:** Learning facts alone does not create new reasoning methods; meta-procedural learning must be evaluated explicitly.

### D11. Procedure learning uses counterexamples and held-out transfer
**Decision:** Use a restricted DSL and a propose/test/counterexample/revise/promotion lifecycle.  
**Reason:** Matching training examples is not evidence of generalization.

### D12. Language starts with a minimal interaction grammar
**Decision:** “Empty” means no pretrained model or preloaded domain knowledge, not zero built-in computational capability.  
**Reason:** A literally empty system cannot parse the teaching command or interpret arbitrary natural language.

### D13. Language coverage is staged and measured
**Decision:** Start with a small compositional English slice, learn lexical/constructional meanings interactively, preserve ambiguity, and expand only through tests.  
**Reason:** Broad non-neural English understanding remains a major unsolved risk.

### D14. Resource budgets are part of the reasoning architecture
**Decision:** Bound steps, depth, candidates, memory, and time for every reasoning task; support graceful stopping and explicit uncertainty.  
**Reason:** Non-neural symbolic search and synthesis can still grow combinatorially.

## Open research risks (updated)
- Broad English language coverage without pretrained models remains the highest-risk subsystem.
- Generalization from sparse examples is difficult; ILP and synthesis need strict bias, counterexamples, and held-out tests.
- The right uncertainty calculus and belief-revision semantics remain undecided.
- Exact primitive DSL, semantic representation, and scheduler policy need formal specification before P0.


## 2026-12-26 — P0 technical design proposals

### D15. Typed relational terms plus rich event/proposition records
**Proposal:** Use typed terms for unification and rule inference, with richer event/proposition records preserving participants, quantification, polarity, modality, time, context, and provenance. Do not reduce all sentence meaning to plain triples.

### D16. Restricted Horn/Datalog-like inference first
**Proposal:** Begin with finite typed terms and a restricted positive rule language. Exclude unrestricted negation and arbitrary host-language execution from P0.

### D17. Dependency-directed justifications before a full TMS
**Proposal:** Track premise/rule dependencies for each conclusion, support explicit retraction and recomputation, and represent conflicts without silent overwrites. Compare a simple justification graph before adopting a full assumption-based TMS.

### D18. Defer Rete optimization until measured
**Proposal:** Start with simple indexed matching and incremental delta evaluation. Implement a Rete-like network only if benchmarks show repeated pattern matching is a bottleneck and memory costs are acceptable.

### D19. Deterministic P0 scheduler
**Proposal:** Use explicit step, depth, rule-firing, candidate, memory, and time budgets with structured termination statuses. Do not learn scheduler policies before baseline cost data exists.

These are research proposals pending formal review and prototype benchmarks, not implementation results.


## 2026-12-26 — Unified learning and memory research

### D20. One shared learning lifecycle over typed knowledge
**Decision:** Use a common experience-to-competence lifecycle for declarative, lexical/constructional, procedural, and meta-procedural learning, while keeping candidate representations and validation criteria type-specific.  
**Reason:** Avoid disconnected learning engines without collapsing unlike knowledge into one generic record.

### D21. Preserve episodes alongside abstractions
**Decision:** Generalized concepts and procedures must link to retained source episodes, examples, counterexamples, and scope.  
**Reason:** Schema-based generalization can improve learning but can also produce false associations and overgeneralization.

### D22. Concept formation is relational and revisable
**Decision:** Concepts may be proposed from recurring relational structure, then generalized, specialized, split, merged, or retired through evidence-driven operations.  
**Reason:** Similarity alone is insufficient; a useful concept should support prediction, explanation, classification, or transfer.

### D23. Memory is a shared provenance-aware store with logical views
**Decision:** Working, episodic, semantic, procedural, meta-procedural, and lexical/constructional memory are logical views over a common record and dependency system, not necessarily separate databases or agents.  
**Reason:** Preserve unified cognition, traceability, and consistent revision.

### D24. Consolidation is re-representation, not a one-way move
**Decision:** Consolidation links episodes, creates abstractions/procedures, updates dependencies, and runs regression checks; previous versions remain recoverable.  
**Reason:** Learning must remain revisable when later evidence changes the interpretation.

These are architecture proposals derived from literature review, not validated implementation results.
