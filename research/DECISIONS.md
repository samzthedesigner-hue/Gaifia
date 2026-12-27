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


## 2026-12-26 — Discovery and adaptive computation

### D25. Discovery uses bounded relational hypothesis testing
**Decision:** Generate concepts and relations through typed relational comparison, generalization, discrimination, and held-out tests; do not equate co-occurrence with understanding or causation.  
**Reason:** Structure-sensitive comparison and inductive rule learning offer interpretable mechanisms, but abstraction and analogy remain difficult and search-sensitive.

### D26. Maintain competing concept boundaries
**Decision:** Use bounded candidate/version-space representations with positive, negative, and near-miss examples. Permit specialization, splitting, and context-specific alternatives.  
**Reason:** A single early definition can overgeneralize; uncertainty and alternatives must remain visible.

### D27. Reasoning-method invention is restricted program induction
**Decision:** Candidate methods are DSL programs derived from traces and validated through replay, counterexamples, held-out transfer, resource checks, and regression.  
**Reason:** New strategies must not execute arbitrary host code or modify the trusted kernel.

### D28. Metareasoning selects computations by expected decision value and cost
**Decision:** Instrument the expected benefit, uncertainty reduction, and resource cost of candidate computations before learning an adaptive scheduler.  
**Reason:** Computation itself consumes scarce resources; the initial priority heuristic is a baseline, not an optimality claim.

### D29. Knowledge reorganization must preserve semantics
**Decision:** Indexing, caching, compression, archival, and concept restructuring require dependency-aware invalidation and before/after equivalence tests.  
**Reason:** Efficiency improvements must not silently change meaning or retain conclusions whose support was removed.

### D30. Context shift is not automatically concept error
**Decision:** Preserve context-specific concept versions and test for environment shift before overwriting an older model.  
**Reason:** Apparent contradiction may arise from a changed context rather than a false prior belief.

These are research-derived design proposals, not empirical validation.


## 2026-12-26 — Operator discovery and safe self-improvement

### D31. Keep the trusted kernel stable while the operator repertoire develops
**Decision:** The primitive kernel remains protected; the developmental layer may compose, abstract, and synthesize higher-level operators in a restricted DSL.  
**Reason:** Gaifia must be able to develop new reusable computational operations without unrestricted runtime self-modification.

### D32. Distinguish composition, abstraction, predicate invention, algorithmic invention, and primitive extension
**Decision:** Classify operator changes by their actual semantic scope. Prefer composition and abstraction before predicate or control-flow invention; kernel primitive changes require human review.  
**Reason:** A macro or cache is not automatically a new reasoning primitive, and this distinction prevents inflated capability claims.

### D33. Self-critique is triggered by observable failure signals
**Decision:** Diagnose repeated prediction errors, proof gaps, counterexamples, ambiguity, contradictions, repeated subgoals, and budget exhaustion as distinct failure classes.  
**Reason:** Knowledge, representation, procedure, language, evidence, and resource gaps require different repair strategies.

### D34. Meta-learning may alter learner policies, not trusted safety invariants
**Decision:** Candidate learner policies may change abstraction selection, candidate ranking, test ordering, clarification decisions, and budget allocation. They may not disable validators, rewrite the interpreter, change primitive semantics, erase provenance, or self-promote.  
**Reason:** The learning mechanism itself can improve through versioned evaluation without granting arbitrary self-modification.

### D35. Promote new operators only through scoped validation and rollback
**Decision:** Require type/effect/resource checks, replay, positive and negative tests, counterexample search, held-out transfer, regression, provenance, and reversible versioning.  
**Reason:** Passing finite examples is not universal proof; later counterexamples must trigger suspension and dependency-aware revision.

### D36. Use reuse-first, abstraction-first, counterexample-directed bounded search
**Decision:** Prefer existing operators and compact abstractions before expanding synthesis; cap candidates, DSL size, depth, steps, memory, tests, and wall time.  
**Reason:** Symbolic synthesis remains vulnerable to combinatorial growth.

These are architecture decisions derived from literature review. No operator invention or self-improvement capability has yet been implemented or tested.


## 2026-12-26 — Representation discovery and controlled change

### D37. Do not force all knowledge into one universal representation
**Decision:** Maintain linked, task-appropriate representational views over shared provenance-aware knowledge: lexical/constructional, propositional/relational, event/process, causal/explanatory, procedural, conceptual-dimension, taxonomic, analogical, and mathematical/constraint views. Introduce each incrementally as evidence and tests justify it.  
**Reason:** Different problems expose different structures; a single flat graph or universal vector space can erase distinctions.

### D38. Representation inadequacy must be diagnosed from observable strain
**Decision:** Track repeated exceptions, collapsed distinctions, role confusion, missing temporal/process structure, graded comparisons, unsupported inference patterns, and context conflicts. Distinguish representation gaps from missing knowledge, parsing errors, procedure failures, and resource limits.  
**Reason:** A failed answer alone does not establish that the representation is inadequate.

### D39. New representations are versioned hypotheses
**Decision:** Candidate relations, dimensions, event structures, concept splits, and cross-view mappings must state what new distinctions they enable and be tested on near misses and held-out tasks.  
**Reason:** Additional ontology complexity is not inherently useful.

### D40. Representation transformations must disclose information loss
**Decision:** Every mapping records source/target versions, preserved information, discarded detail, assumptions, ambiguity, inverse mapping where possible, and regression evidence. Preserve source episodes and prior representations.  
**Reason:** Abstraction and reinterpretation can silently change meaning.

### D41. Conceptual dimensions must be explicit and task-scoped
**Decision:** Permit typed scalar, ordinal, categorical, interval, or declared metric dimensions where supported; do not require neural embeddings or a universal distance metric.  
**Reason:** Graded similarity can matter, but different domains and tasks require different comparison structures.

### D42. Text-only evidence limits initial representation discovery
**Decision:** Initial Gaifia may learn dimensions and structures from described observations and explicit comparisons, but must not claim sensory grounding or direct access to unprovided modalities.  
**Reason:** The first system is text-only.

These are research-derived architecture decisions, not implementation or capability results.


## 2026-12-26 — Autonomous question discovery and evidence-seeking

### D43. Inquiry is a bounded controller over unified cognition
**Decision:** Generate and prioritize questions from explicit gaps, prediction failures, contradictions, task failures, representation strain, and user goals. Inquiry is not a separate agent or a novelty-seeking reward loop.  
**Reason:** The system needs to choose what to learn next while remaining integrated with shared memory, reasoning, representation, and learning.

### D44. Separate four inquiry motivations
**Decision:** Track epistemic, instrumental, competence-development, and representational inquiry separately.  
**Reason:** Learning what is true, learning what helps a goal, learning what procedure works, and discovering missing distinctions have different success criteria.

### D45. Information gain is not sufficient value
**Decision:** Rank eligible inquiries using relevance, hypothesis discrimination, source reliability, expected learning progress, decision impact, risk, and resource/interaction cost. Preserve component estimates and compare against simple baselines.  
**Reason:** A high-information question can be irrelevant, unreliable, or too expensive.

### D46. Initial inquiry remains internal and user-mediated
**Decision:** Initially allow memory/test inspection, synthetic sandbox experiments, and user clarification only. External access and real-world side effects remain disabled unless explicitly authorized for a specific action.  
**Reason:** Curiosity does not confer permissions; autonomous exploration must not become unauthorized access or action.

### D47. Inquiry policies require held-out evaluation
**Decision:** Measure learning progress on frozen task families and compare inquiry selection against fixed-priority, round-robin, random, and information-gain baselines under equal budgets.  
**Reason:** Novelty, surprise, or training-set improvement alone does not establish useful learning.

These are proposed architecture decisions derived from research review. The inquiry controller has not been implemented or tested.


## 2026-12-26 — Integrated cognitive architecture

### D48. Use one shared cognitive state and control loop
**Decision:** Implement the architecture initially as a modular monolith with a shared provenance-aware state, a single deterministic scheduler, and typed module contracts.  
**Reason:** Separate agents or services would add synchronization and consistency costs before there is evidence they are needed.

### D49. Treat durable cognitive changes as versioned transactions
**Decision:** Every accepted belief, concept, procedure, or representation update records its evidence, scope, validator result, dependencies, new version, and rollback pointer. Rejected/deferred candidates remain auditable without overwriting supported state.  
**Reason:** Learning and self-improvement must be reversible and dependency-aware.

### D50. Enforce explicit execution and permission boundaries
**Decision:** All generated procedures execute only through a restricted typed DSL and protected operation registry with hard resource guards. External access remains disabled by default and requires scoped authorization.  
**Reason:** New capabilities must not imply arbitrary code execution or self-granted permissions.

### D51. Build in dependency order and gate capability claims
**Decision:** Implement trusted substrate and P0 reasoning before persistent learning, broader language, procedure synthesis, representation discovery, and adaptive inquiry. Each gate requires executable tests and recorded results.  
**Reason:** Component research must become measurable working software incrementally; documentation is not implementation evidence.

### D52. Start as a modular monolith
**Decision:** Keep module boundaries explicit but implement one compact process and shared state initially. Reconsider concurrency or service separation only after measured bottlenecks.  
**Reason:** The project targets constrained hardware and has no demonstrated need for distributed execution.

These decisions define the integration baseline; they remain proposals until prototype evidence supports or revises them.


## 2026-12-26 — Demand-activated cognitive subsystems

### D53. Separate sparse activation from lazy loading
**Decision:** Gaifia should select a task-relevant subset of cognitive resources and load only those resources into active memory. Conditional activation and physical residency are separate mechanisms and must be measured separately.  
**Reason:** Sparse computation does not automatically reduce total memory residency; lazy loading/offloading is a distinct runtime concern.

### D54. Use explicit knowledge and competence partitions, not neural experts
**Decision:** The selectable units are typed knowledge partitions, validated procedures, language constructions, inference operators, and representation resources over one shared cognitive state. Do not adopt neural MoE experts or a neural gating network.  
**Reason:** This preserves Gaifia's non-neural, no-pretrained-model direction while borrowing demand-driven activation.

### D55. Start with deterministic routing; learn routing from validated episodes later
**Decision:** The initial activation planner uses inspectable task requirements, types, preconditions, dependencies, provenance, and measured costs. Later routing-policy changes are candidates learned from audited outcomes and must pass held-out evaluation against a frozen baseline.  
**Reason:** There is no trained router or training pipeline today, and an opaque learned gate would be premature.

### D56. Durable knowledge is not cache memory
**Decision:** Persistent storage is authoritative; resident cache and task workspace are disposable copies with explicit version checks. Eviction never deletes durable knowledge or changes belief status.  
**Reason:** Memory pressure must not cause accidental forgetting or semantic changes.

### D57. Demand loading must preserve completeness and expose misses
**Decision:** A retrieval/activation miss returns an explicit incomplete or unknown state and may trigger bounded expansion; it must not be silently treated as proof that knowledge is absent.  
**Reason:** A sparse planner can fail by not selecting relevant knowledge, so routing recall must be measured independently of reasoning accuracy.

These are proposed design decisions, not implementation results. See [DEMAND_ACTIVATED_COGNITIVE_SUBSYSTEMS.md](DEMAND_ACTIVATED_COGNITIVE_SUBSYSTEMS.md).


## 2026-12-26 — Resource-bounded training and portable execution

### D58. Separate developmental learning from neural weight training
**Decision:** Gaifia's core training means experience-driven acquisition and validated development of typed knowledge, procedures, representations, and learner policies—not gradient-based neural weight optimization.  
**Reason:** This matches the non-neural core constraint and avoids importing neural training assumptions into the design.

### D59. Use GitHub Actions as the initial finite batch-compute laboratory
**Decision:** Use standard hosted CPU runners for CI, reproducible benchmarks, bounded learning batches, consolidation, held-out evaluation, and packaging. Treat each runner as disposable and checkpoint between shards.  
**Reason:** The current private-repository standard Linux runner allocation is materially larger than Render Free, but jobs are time-limited, ephemeral, and subject to included usage/billing.

### D60. Keep Render Free out of the primary batch-training path initially
**Decision:** Render Free may host a lightweight API/control plane and small bounded operations; it is not assumed to be the main trainer.  
**Reason:** 512 MB RAM, 0.1 CPU, ephemeral filesystem, restarts, and lack of free background workers make it a poor fit for substantial batch learning.

### D61. Use Cloudflare Workers/Workflows primarily for orchestration and I/O
**Decision:** Use Workers for ingress, scheduling, validation, and storage coordination; use Workflows for durable orchestration/retries where appropriate. Do not treat Free Workers' CPU allowance as a general training server.  
**Reason:** Documented per-invocation CPU limits are very small relative to potentially expensive symbolic search and synthesis.

### D62. Canonical cognitive state must be provider-independent and external to compute runners
**Decision:** Store authoritative structured state in one primary transactional database and large immutable artifacts in object storage. No provider's ephemeral filesystem or runner workspace is authoritative.  
**Reason:** Enables portable inference, resumable training, and provider replacement.

### D63. Learning jobs must be resumable and idempotent
**Decision:** Use leases, durable job cursors, staging candidates, idempotency keys, verified object uploads, atomic database commits, and checkpoint-after-commit ordering.  
**Reason:** Jobs may be interrupted or retried; exactly-once execution cannot be assumed, but duplicate effects must be prevented.

### D64. Reduce repeated computation, not validation standards
**Decision:** Prefer delta evaluation, DACS selective loading, dependency indexes, reuse-first synthesis, deterministic caches, bounded shards, and staged test ordering. Do not remove counterexamples, held-out transfer, or regression checks just to fit a free tier.  
**Reason:** Resource efficiency must not be purchased by weakening evidence of learning.

### D65. Programming is a competence track within the unified brain
**Decision:** Include programming comprehension, procedure construction, code generation, debugging, and test-driven revision in the long-term capability roadmap, using the same cognitive state, learning lifecycle, and reasoning engine.  
**Reason:** Programming is a demanding transferable problem-solving domain; a separate coding agent/brain would duplicate the architecture and undermine unity.

These decisions are architecture proposals informed by provider documentation. No training job, AI implementation, or capability benchmark has yet run.


## 2026-12-26 — External learning sources and optional AI assistance

### D66. Use source-independent learning acquisition
**Decision:** Dataset repositories, human teaching, optional AI-assisted lessons, and Gaifia's own experience must enter through adapters into one shared learning lifecycle.  
**Reason:** Learning should not depend on a single provider or confuse the source of information with its validity.

### D67. Hugging Face is the initial dataset discovery catalogue
**Decision:** Build metadata-first discovery for public Hugging Face datasets, with pinned revisions and bounded previews/samples. Do not mirror or bulk-download repositories by default.  
**Reason:** The Hub provides broad dataset discovery and streaming, while metadata-first inspection limits bandwidth, storage, and compute costs.

### D68. Dataset eligibility fails closed
**Decision:** Require provenance, revision identity, licence/terms review, content and quality checks, safety screening, split integrity, and resource fit before automatic ingestion. Unknown or incompatible licence evidence requires review and blocks automatic use.  
**Reason:** Public availability is not equivalent to permission, correctness, safety, or suitability.

### D69. Dataset ingestion is not learning
**Decision:** Preserve source-row provenance through normalization and require held-out transfer beyond retrieval or memorization before crediting a learning result.  
**Reason:** Import volume and training-set performance do not demonstrate acquired competence.

### D70. External AI teaching is optional and non-authoritative
**Decision:** External models may propose curricula, explanations, examples, counterexamples, and critiques only through an opt-in adapter with explicit cost and privacy limits. Generated material requires independent verification and provenance.  
**Reason:** Gaifia must learn and operate without external AI; a generator must not self-certify its own output.

### D71. Keep dataset discovery separate from model acquisition
**Decision:** The Hugging Face integration targets dataset repositories and data files only. It must not download pretrained model weights or call model inference endpoints as part of the core learning path.  
**Reason:** The project remains an independently developed, non-neural cognitive architecture.

These are design decisions, not implementation results. See [EXTERNAL_LEARNING_SOURCES_AND_AI_ASSISTED_DEVELOPMENT.md](EXTERNAL_LEARNING_SOURCES_AND_AI_ASSISTED_DEVELOPMENT.md).


## 2026-12-27 — First executable learning engine

### D72. Build the first learner around a narrow executable proof, not broad feature count
**Decision:** Implement G0 trusted substrate and G1 sound structured reasoning before autonomous research, broad language, external tools, or personality adaptation.  
**Reason:** The repository currently contains architecture research but no executable cognitive kernel. A small falsifiable experiment is the shortest route to evidence.

### D73. Use structured typed tasks before claiming open-English learning
**Decision:** The first learning experiments use typed terms, facts, rules, queries, and labelled examples. Natural-language parsing is a separate later gate.  
**Reason:** This isolates reasoning and learning correctness from the difficult problem of broad non-neural language interpretation.

### D74. Compare incremental maintenance against full recomputation
**Decision:** Treat full recomputation as the correctness oracle; incremental insertion and retraction must produce identical supported conclusions and proof validity after every update.  
**Reason:** Incremental computation is only useful if it preserves semantics. Measure work saved and dependency-memory overhead, including cases with alternative proofs.

### D75. Research bounded failure-directed rule induction
**Decision:** Prototype a restricted generate-test-constrain learner inspired by Popper/inductive logic programming, with explicit positive, negative, near-miss and held-out examples.  
**Reason:** Counterexamples should prune candidate search and improve generalization; candidate search must remain finite and inspectable.

### D76. Begin with controlled synthetic curricula, then expand to external datasets
**Decision:** Use independent synthetic generators for the first learning gates; add Hugging Face and other external corpora only after schema adapters, provenance, licence review, split hygiene and transfer evaluation exist.  
**Reason:** Controlled ground truth and hard negatives make the first experiments reproducible and prevent large noisy corpora from hiding basic defects.

### D77. Train tool-use competence first against deterministic mock tools
**Decision:** Represent tools as typed action schemas and train goal-to-tool selection, argument construction, postcondition checking and failure recovery in a mock environment before enabling live side effects.  
**Reason:** This tests transferable tool competence without granting unproven code execution or external permissions.

### D78. Separate learned safety recognition from protected safety enforcement
**Decision:** Teach the system to recognize risky and untrusted inputs, but enforce permissions, resource limits, confirmation, audit and rollback in the protected kernel. Identity facts and communication style are versioned learning targets that cannot override truthfulness or safety invariants.  
**Reason:** A learned policy must never be able to learn around the controls that contain it.

These decisions define the next executable research phase. They are not evidence that the engine or any listed capability has been implemented.


## 2026-12-27 — First executable G0 substrate

### D79. Implement the trusted substrate before inference
**Decision:** Start the executable system with typed terms/atoms, provenance-bearing records, dependency validation, deterministic serialization, stable digests, and explicit resource budgets.  
**Reason:** Later reasoning and learning must operate over validated, inspectable state with bounded resource use.

### D80. Keep the first G0 store in-memory and explicitly temporary
**Decision:** The first substrate uses an in-memory store; durable persistence, transactional updates, checkpointing and recovery are separate gates.  
**Reason:** Avoid prematurely committing to a storage architecture before the record semantics and workload are measured.

### D81. G0 passing tests do not establish learning
**Decision:** Treat G0 tests as substrate correctness only. No learning claim is permitted until G1 inference and held-out rule acquisition experiments pass.  
**Reason:** Data structures and deterministic bookkeeping are necessary foundations, not evidence of acquired competence.


## 2026-12-27 — G1 positive relational inference

### D82. Start with typed, function-free positive Horn inference
**Decision:** Implement typed unification and bounded forward chaining over finite ground facts and safe positive rules, with proof traces.  
**Reason:** This creates a small inspectable inference engine before adding negation, arithmetic, open-ended terms or language parsing.

### D83. Keep rule learning separate from rule execution
**Decision:** G1 accepts supplied rules; candidate rule induction is a later milestone after the inference oracle and evaluation splits are stable.  
**Reason:** Separating execution correctness from acquisition prevents a faulty reasoner from being mistaken for a learner.

### D84. Report budget exhaustion as incomplete
**Decision:** If inference exhausts its step, candidate or time budget, return the partial known state with an explicit incomplete status; never silently present it as a complete closure.  
**Reason:** Resource-bounded reasoning must preserve the distinction between false, unknown and not yet computed.


## 2026-12-27 — G2 semi-naive inference

### D85. Preserve a naive reference evaluator
**Decision:** Keep the straightforward full-recomputation evaluator as a correctness oracle while introducing optimized evaluation.  
**Reason:** Optimizations must be compared against an independently understandable baseline.

### D86. Use semi-naive delta evaluation for positive recursive rules
**Decision:** For each rule-body position, evaluate joins with that position restricted to the previous round's delta and other positions drawn from known facts. Deduplicate new conclusions before the next round.  
**Reason:** Any newly derived conclusion must depend on at least one newly available premise; previously closed combinations need not be regenerated each round.

### D87. Defer deletion/retraction until proof support is explicit
**Decision:** G2 supports insert-only closure. Do not implement fact deletion until the system can track all independent justifications and dependent conclusions.  
**Reason:** Removing a fact must not retract a conclusion that still has another valid proof.

 
## 2026-12-27 — G3 bounded relational rule induction

### D88. Learn candidate rules from examples, not from preloaded target rules
**Decision:** Begin rule induction with a finite typed grammar of two-link binary relation compositions, scored against positive and negative target examples using the G1 inference oracle.  
**Reason:** This creates a small falsifiable acquisition experiment before expanding to arbitrary program synthesis.

### D89. Candidate fit is not proof of truth
**Decision:** Keep induced rules as proposals; require counterexamples, held-out transfer, regression and provenance-aware promotion before they become durable competence.  
**Reason:** Multiple hypotheses can fit a small training set, and accidental correlations must not be silently promoted.

### D90. Bound hypothesis generation and inference together
**Decision:** Candidate enumeration and candidate evaluation consume explicit shared budgets and return an incomplete result on exhaustion.  
**Reason:** Search growth must remain observable and bounded on consumer hardware.


## 2026-12-27 — G4 multi-episode counterexample revision

### D91. Re-evaluate candidate rules against accumulated episodes
**Decision:** Maintain an explicit in-memory induction session that accumulates labelled examples and background facts, then re-scores candidates after each new episode.
**Reason:** A rule that fits an initial sample must remain revisable when later evidence contradicts it.

### D92. Preserve revision events and reject contradictory labels
**Decision:** Record which previously acceptable candidates remain, become invalidated, or newly fit; reject contradictory labels and do not commit invalid episodes.
**Reason:** Learning must expose its revisions and protect the integrity of accumulated evidence.

These are prototype semantics. Durable memory, provenance-linked transactions, and general hypothesis revision remain future work.


### D93. Incomplete induction cannot revoke prior competence
**Decision:** If candidate enumeration or evaluation exhausts its budget, return an uncommitted incomplete event and preserve the previous accepted candidate state.
**Reason:** Absence from a partial search is not evidence that a previously supported candidate has been disproved.


## 2026-12-27 — G5 generated generalization benchmark

### D94. Separate training, validation and final test entities
**Decision:** G5 uses independently generated train, validation and test graphs with disjoint entity identifiers. Candidate induction receives training only; the selected rule is frozen before validation and test.
**Reason:** New entity identifiers and graph combinations provide a direct check against exact-example memorization and reduce test leakage.

### D95. Compare learned candidates with explicit baselines
**Decision:** Report exact-example memorization and a hand-authored oracle rule alongside the induced candidate.
**Reason:** A learner should outperform a recall-only baseline while remaining consistent with a known upper-bound implementation. The oracle is not presented as a learning competitor.

### D96. State the benchmark's hypothesis-space limitation
**Decision:** G5 results are valid only for synthetic two-link relational compositions until evaluated on task families outside that grammar.
**Reason:** The current learner is designed around this hypothesis space; success cannot establish arbitrary concept discovery or general intelligence.


## 2026-12-27 — G6 bounded variable-length chain induction

### D97. Extend relational induction with a configurable chain grammar
**Decision:** Add a separate G6 learner that enumerates typed binary relation chains with configurable body-length bounds and both argument orientations, while preserving G3's fixed two-link API.
**Reason:** The next falsifiable expansion is to test whether the learner can fit a three-link target that G3 cannot, without hard-coding a domain-specific pattern.

### D98. Prefer the least complex exact candidate
**Decision:** Rank exact-fitting candidates by body length after coverage errors; a shorter exact chain must outrank a longer exact chain.
**Reason:** Search should avoid unnecessary complexity when a simpler candidate explains all labelled evidence. This is a ranking preference, not a truth guarantee.

### D99. Keep the grammar boundary explicit
**Decision:** G6 supports linear chains of typed binary relations only. Branching rules, recursion, negation, arithmetic, general DSL synthesis, and automatic promotion remain out of scope.
**Reason:** Passing a three-link synthetic benchmark establishes expansion within this grammar, not unrestricted concept or program discovery.

**Verified evidence:** GitHub Actions run 26 (52115214978), commit `6d842dcd10f65010d90f56ad764eacea2393601d`, passed all 42 repository tests, including four G6 tests.


## 2026-12-27 — G7 bounded branching relational induction

### D100. Search connected relational body graphs, not only linear chains
**Decision:** Add a separate G7 learner that enumerates connected typed binary body graphs with shared variables, including branches and cycles, while keeping the trusted G1 inference engine unchanged.
**Reason:** Many useful relations depend on multiple simultaneous constraints; a linear chain cannot express every conjunction or shared-endpoint condition.

### D101. Require connectedness and explicit complexity bounds
**Decision:** G7 candidates must form one connected graph, use a caller-bounded number of body atoms and variables, and consume explicit candidate/inference budgets.
**Reason:** Disconnected conjunctions can create accidental correlations and needlessly expand search. Explicit bounds make the hypothesis space inspectable and resource-limited.

### D102. Evaluate branching discovery on disjoint entities
**Decision:** The initial G7 benchmark uses two synthetic typed task families with triangular three-relation conditions and separate entity identifiers for training and held-out application.
**Reason:** The test asks whether a candidate graph pattern transfers beyond memorized entity pairs. Synthetic success does not establish broad concept discovery.

**Verified evidence:** GitHub Actions run 33 (52123269224), commit `9e3ca1e2759712c972995681437bae61873e25c3`, passed all 46 tests, including all four G7 tests. The first G7 run exposed benchmark shortcuts; the corrected dataset added direct-only and chain-only decoys before the passing run.


## 2026-12-27 — G8 evidence-driven representation selection

### D103. Compare representation families on identical evidence
**Decision:** G8 coordinates the existing chain and connected-graph learners over the same facts and labels, with a shared resource budget.
**Reason:** A representation should be selected because it explains the observations, not because the task name or developer preselected a structure.

### D104. Incomplete search cannot lose a representation contest
**Decision:** G8 declares no winner unless every compared family completes. Candidate absence in a partial search is not negative evidence.
**Reason:** Resource exhaustion must not bias selection toward the family that happened to finish first.

### D105. Keep selection distinct from representation invention
**Decision:** The initial G8 gate selects among predefined chain and connected-graph grammars. It does not claim to invent new representation families or intermediate concepts.
**Reason:** The next capability must be demonstrated separately with controlled experiments and held-out evaluation.

**Initial G8 tests:** T127–T130. Verified: GitHub Actions run 52123860697 passed all 50 repository tests (G0–G8). An earlier transfer fixture failed because it changed the semantic context between train and held-out facts; the fixture was corrected and the full suite passed.


## 2026-12-27 — G9 reusable intermediate relation invention

### D106. Invent reusable predicates by factoring repeated learned structure
**Decision:** G9 searches for a common proper ordered prefix across at least two candidate chain rules for distinct target predicates. It introduces one typed binary intermediate predicate defined by that prefix and rewrites each target rule to reuse it.
**Reason:** Repeated structure across procedures is a bounded, testable source of abstraction and a first step beyond selecting predefined representation families.

### D107. Keep invention bounded and proposal-only
**Decision:** The initial invention grammar requires one external start variable and one boundary variable shared by prefix and suffix. Search consumes explicit budget; incomplete search returns no invention. The result is not automatically promoted.
**Reason:** This prevents an opaque or partial synthesis result from silently becoming trusted competence.

### D108. Distinguish relational factoring from unconstrained concept invention
**Decision:** G9 is described as common-subexpression factoring across learned chain rules, not arbitrary concept invention. Raw-observation concept discovery, non-prefix subgraph invention, semantic naming, and revision remain future work.
**Reason:** The source rules already expose the repeated structure; the demonstrated novelty is the reusable abstraction and its cross-procedure application.

**Initial G9 tests:** T131–T135. Verified: GitHub Actions run 52124677384 passed all 55 repository tests across G0–G9 (test step: 0.782 seconds).
\n\n## 2026-12-27 — G10 abstraction efficiency\n\n### D109. Measure abstraction benefit against an unfactored correctness baseline\n**Decision:** Compare original procedures with G9-factored procedures on identical facts and equal budgets. Require exact closure equivalence over the original predicate vocabulary and measure deterministic inference join attempts.\n**Reason:** A compact abstraction is not necessarily computationally cheaper; definition and extra inference stages have costs that must be counted.\n\n### D110. Treat abstraction efficiency as workload-dependent\n**Decision:** Report the number of procedures reusing an abstraction and compare savings as reuse grows. Do not claim universal benefit from one synthetic workload.\n**Reason:** Reuse can amortize shared computation, while low-reuse workloads may pay overhead without benefit.\n\n### D111. Keep operation counts distinct from hardware performance\n**Decision:** G10's first benchmark reports deterministic join-attempt counts, not wall-clock speed, memory, energy, or mobile latency.\n**Reason:** Operation counts are reproducible across CI runners; hardware performance needs separate controlled device benchmarks.\n\n**Initial G10 tests:** Four tests cover semantic equivalence, positive join-attempt savings, reuse scaling, and fail-closed budget exhaustion. Verified: GitHub Actions run 52125119921 passed all 59 tests across G0–G10 (test step: 1.483 seconds).\n\n\n## 2026-12-27 — G11 observation-first motif discovery\n\n### D112. Mine recurring relational motifs directly from observations\n**Decision:** Add a bounded miner for recurring typed, directed two-edge paths in ground binary observations. Candidate support is counted over distinct ordered endpoint pairs; no previously induced target rules or task-specific target labels are required.\n**Reason:** This tests whether reusable relational structure can be proposed from experience itself, rather than only factored out of already learned procedures.\n\n### D113. Frequency nominates abstractions but does not validate them\n**Decision:** G11 outputs proposal-only intermediate relation definitions, enforces context/type/orientation boundaries and minimum support, and returns no partial proposals after budget exhaustion.\n**Reason:** A recurring pattern may be irrelevant or spurious. Later gates must add contrastive evidence, usefulness tests, revision, and provenance-aware promotion.\n\n**Initial G11 tests:** Four tests cover observation-first discovery, held-out execution, rare-pattern rejection, and budget exhaustion. Verified: GitHub Actions run 52125630495 passed all 63 tests across G0–G11 (test step: 2.505 seconds).\n

## 2026-12-27 — G12 contrastive abstraction evaluation

### D114. Evaluate motif proposals against positive and negative evidence
**Decision:** G12 executes each G11 motif proposal and scores predicted contextual endpoint pairs against explicit positive and negative labels using precision, recall, and F1.
**Reason:** Frequency can nominate a recurring structure but cannot distinguish a useful abstraction from a frequent distractor.

### D115. Require positive predictive evidence and fail closed on resource exhaustion
**Decision:** A proposal is eligible only when it predicts at least one positive pair and meets caller-defined precision and recall thresholds. Discovery and evaluation share one resource budget; incomplete work returns no partial scores or selected proposal.
**Reason:** A frequent candidate with no demonstrated positive utility must not be selected, and partial search must not masquerade as evidence.

### D116. Treat counterexamples as revision evidence, not automatic truth
**Decision:** New negative labels are evaluated against the same candidate and can reduce its score or make it ineligible. Proposals remain ephemeral and are not promoted to trusted knowledge.
**Reason:** This provides a controlled revision test while avoiding premature durable competence claims.

**Initial G12 tests:** Five tests compare a frequent distractor with a lower-frequency useful motif, inject a later counterexample, reject contradictory labels, verify fail-closed budgets, and reject candidates without positive evidence. Verified: GitHub Actions run 52127132010 passed all 68 repository tests across G0–G12 (test step: 2.024 seconds).


## 2026-12-27 — G13 active inquiry

### D117. Test hypothesis disagreement before probabilistic uncertainty
**Decision:** Start active inquiry with explicit version-space disagreement and compare it with seeded random selection. Do not claim a separate uncertainty strategy when uncertainty is computed from the same binary committee votes; those rankings are equivalent in this setting.
**Reason:** Gaifia currently has explicit symbolic candidate hypotheses, not calibrated probabilities. The initial mechanism should match what the system actually represents.

### D118. Keep query selection blind to unrevealed labels
**Decision:** The selector receives candidate predictions, the query pool, and previously revealed labels only. The oracle label is accessed only after the query has been selected.
**Reason:** Prevent label leakage and make the inquiry experiment reproducible.

### D119. G13 remains proposal-level inquiry
**Decision:** G13 may request labels and narrow a candidate set, but it cannot promote a candidate into trusted knowledge.
**Reason:** Query efficiency does not establish truth, semantic usefulness, or durable competence.


## 2026-12-27 — G14 arithmetic procedure induction

### D120. Test procedural learning beyond relational representations
**Decision:** Add a bounded arithmetic-expression learner as a separate domain experiment. It uses a supplied grammar of variables, constants, addition, subtraction and multiplication, with exact bounded evaluation.
**Reason:** The earlier gates were heavily concentrated on relational graph structures. A second representation family is needed before claiming that Gaifia's learning lifecycle is not tied to one domain.

### D121. Preserve ambiguity and fail closed
**Decision:** Retain all exact candidate fits, select only a unique minimum-complexity fit, report ambiguity when evidence does not distinguish equally simple procedures, and select nothing after budget exhaustion.
**Reason:** Finite examples underdetermine arbitrary functions; a learner must not confuse one convenient fit with a uniquely identified procedure.

### D122. Require held-out numerical transfer and counterexample revision
**Decision:** Evaluate arithmetic candidates on disjoint input pairs and add counterexamples that eliminate previously consistent candidates. Compare against exact-pair memorization and enforce operation/magnitude budgets.
**Reason:** Training-example fit alone is not competence. A procedure must apply beyond the examples and revise when new evidence contradicts it.

**Initial G14 verification:** GitHub Actions run 52141065522 passed all 81 repository tests across G0–G14 (test step: 2.626 seconds). Seven G14 tests include four-family held-out transfer (addition, subtraction, multiplication and square-plus), ambiguity handling, counterexample filtering, out-of-grammar rejection, and resource guards.


## 2026-12-27 — G15 persistent cognitive state

### D123. Add a minimal durable state boundary
**Decision:** Wrap the G0 cognitive store with versioned, deterministic JSON snapshots, a content digest, staged mutations and atomic file replacement.
**Reason:** Learning that disappears after process exit cannot support cumulative development; persistence must be tested before designing higher-level consolidation.

### D124. Validate state before loading or restoring
**Decision:** Verify schema and digest, reconstruct records with provenance/status/version/dependencies, and reject missing or cyclic dependency graphs. Restore validates the full replacement before committing it.
**Reason:** Corrupt or incomplete memory must not silently enter the active cognitive state.

### D125. Keep rollback explicit and distinguish integrity from authentication
**Decision:** Support restoring a previously captured valid snapshot; document that an unkeyed SHA-256 digest detects accidental corruption but does not authenticate against an attacker who can rewrite both payload and digest.
**Reason:** Safe revision needs recoverability, while security claims must match the mechanism.

**Initial G15 verification:** GitHub Actions run 52141379972 passed all 87 repository tests across G0–G15 (test step: 1.401 seconds). Six G15 tests cover restart recovery, provenance/dependencies/status/version, rollback, corruption detection, failed-write isolation and dependency-order-independent loading.


## 2026-12-27 — Persistent procedural competence

### D117. Persist only independently validated procedures
**Decision:** G16 promotes an arithmetic procedure only after a unique minimum-complexity training fit passes a disjoint validation set; it stores structured expression data with provenance and executes only active, supported grammar versions through the restricted evaluator.  
**Reason:** A transient candidate is not durable competence. Persistence must not turn an unvalidated hypothesis into trusted knowledge.  
**Evidence:** G16, GitHub Actions run 52143512978, six tests; full G0–G16 regression passed 93/93.  
**Boundary:** The lifecycle is currently implemented only for the narrow G14 arithmetic grammar. This does not establish general procedural memory.


## D118 — Shared procedure lifecycle passed its narrow gate (2026-12-27)

**Decision:** Retain a representation-independent procedure envelope and lifecycle API, with explicitly registered representation-specific adapters.

**Evidence:** G17 integrated G14 arithmetic expressions and G3 relational Horn rules through common persistent promotion and execution. Restart, held-out validation, malformed/unknown-domain rejection and retraction refusal are covered. GitHub Actions run 52144093794 passed 97 tests in 2.646 seconds.

**Boundary:** This proves lifecycle interoperability only. It does not prove shared concept formation, cross-domain transfer, robust noisy learning, or general intelligence. Synthetic validation remains a limitation.

**Next:** G18 tests active inquiry across multiple generated worlds with noisy/missing observations and distribution shift, comparing random, uncertainty and hypothesis-disagreement strategies.


## D119 — Next gate targets robust evidence acquisition (2026-12-27)

**Decision:** After G17, prioritize G18 rather than adding another procedure grammar. Test active inquiry across multiple generated worlds with noisy labels, missing responses, contradictions, distribution shift and misspecified hypothesis sets. Compare random, disagreement, uncertainty and information-gain strategies under paired seeds. Preserve abstention when evidence is insufficient.

**Status:** Protocol drafted in `research/G18_ROBUST_ACTIVE_INQUIRY.md`; no implementation or result is claimed yet.
