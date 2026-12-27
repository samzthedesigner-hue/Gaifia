# Evaluation and Test Plan

**Status:** Active; G0–G14 executable learning-mechanism tests are implemented and passing  
**Updated:** 2026-12-27

## 1. Evaluation rules

- Every test has a defined input, expected property, pass/fail rule, and reproducible seed where applicable.
- Separate language interpretation tests from reasoning tests. Structured-input reasoning must not be presented as proof of English understanding.
- Separate knowledge acquisition from retrieval. A system passes a learning test only if it can use acquired information in a novel task.
- Include held-out examples and counterexamples; avoid testing only on examples used to create a rule.
- Record correctness, calibration, transfer, latency, peak memory, CPU time, persistent storage, and regression effects.
- Report failures and partial results. Never invent results or report a planned test as completed.
- Run deterministic core tests on GitHub-hosted CPU runners. Local phone/laptop profiling is required before claiming device suitability.

## 2. Test tracks

### T9 — Cross-domain arithmetic procedure induction (G14)
**Question:** Can a bounded example-driven learner infer an executable arithmetic expression and transfer it to unseen numerical inputs?

Protocol: provide examples for hidden functions from a declared expression grammar; hold out disjoint input pairs; retain ambiguity when multiple equally simple expressions fit; inject counterexamples; compare with exact-pair memorization; enforce candidate, step, depth and magnitude budgets.

Pass criteria: exact held-out transfer on the declared synthetic function families, correct ambiguity and counterexample behavior, no selection after incomplete search, and reproducible full-regression success. This does not establish general mathematical understanding.

### T1 — Symbolic representation and composition
**Question:** Can the system represent facts and compose relations correctly?

Cases:
- If all A are B and x is A, infer x is B.
- Handle existential vs universal statements without confusing them.
- Preserve negation and quantifier scope.
- Reject conclusions whose required premise is missing.

Pass criteria: all formal test cases produce the expected result; every conclusion includes a derivation trace; unsupported conclusions are rejected.

### T2 — Deduction, uncertainty, and revision
**Question:** Can it distinguish deduction from uncertain inference and revise beliefs?

Cases:
- Deduce only when premises entail the conclusion.
- Generate an abductive explanation without labelling it proven.
- Revise a provisional belief after contradictory evidence.
- Keep context-specific statements from overwriting general statements.

Pass criteria: no invalid deductive conclusion in the fixed suite; uncertainty and evidence are visible; revision preserves provenance and prior versions.

### T3 — Teach-and-apply learning
**Question:** Does teaching produce usable competence rather than a searchable record?

Protocol:
1. Start from a clean knowledge store.
2. Teach a small domain through facts and examples.
3. Ask direct questions and structurally new application questions.
4. Ask counterfactual and contrastive questions.
5. Restart the process and verify persistence.

Pass criteria: correct use of the taught information on held-out applications; no credit for verbatim retrieval alone; report exact scope and failure cases.

### T4 — Experience-to-procedure learning
**Question:** Can a solved task become a reusable procedure?

Protocol:
1. Give the system a bounded task family.
2. Let it solve several examples using primitive operations.
3. Ask it to propose a restricted procedure from the traces.
4. Validate on training examples, counterexamples, and held-out variants.
5. Compare operation count and correctness with solving from scratch.

Pass criteria: procedure passes all required tests, improves or preserves correctness, and shows transfer to held-out cases. A memorized lookup table fails.

### T5 — Procedure generalization and safety
**Question:** Can candidate procedures be tested and safely rejected?

Cases:
- Over-generalized procedure that succeeds on examples but fails on a counterexample.
- Ill-typed operation.
- Infinite or excessive loop.
- Excessive search expansion.
- Attempt to access forbidden operations.

Pass criteria: invalid candidates are rejected, budgets terminate execution, runtime remains protected, and rejection is auditable.

### T6 — English compositional understanding
**Question:** Does the language layer preserve sentence meaning?

Minimal pairs:
- "I bought the phone because it was cheap."
- "I didn't buy the phone because it was cheap."
- "I didn't buy the phone because it was expensive."
- "Every student read a book."
- "A student read every book."
- "If the switch is on, the light may turn on."
- "The light is on because the switch was on earlier."

Also test pronouns, tense, modality, conditionals, comparison, and ambiguous attachment.

Pass criteria: correct structured interpretation on the declared supported grammar; ambiguity is flagged when unresolved; unsupported constructions trigger clarification/abstention rather than fabricated parses. Report coverage separately from accuracy.

### T7 — Dialogue state and correction
**Question:** Can the system maintain context and learn from corrections?

Protocol:
- Establish a fact in one turn.
- Refer to it indirectly in later turns.
- Introduce a correction.
- Ask a question requiring the corrected version.
- Restart and check persisted knowledge with provenance.

Pass criteria: correct reference resolution within declared limits; corrected information is used; old version remains auditable; correction does not erase unrelated facts.

### T8 — Resource and endurance tests
Measure:
- cold-start and warm-start latency;
- CPU time per task;
- peak resident memory;
- persistent store size;
- growth per 1,000 learned records;
- inference time as graph/rule size grows;
- worst-case bounded search behavior;
- recovery after interruption.

Initial engineering target: run core tests on a standard GitHub-hosted CPU runner and keep memory low enough to leave ample room within an 8 GB development laptop. Do not set an unsupported fixed RAM promise before prototypes are measured.

### T9 — Regression and forgetting
After each learning update:
- rerun all previously passed tasks;
- test dependent procedures;
- test contradictory and superseded knowledge;
- verify rollback;
- compare before/after competence.

Pass criteria: no unexplained regression; intentional revision is documented with affected tests and provenance.

## 3. Baselines and comparisons

Compare the same task against:
1. primitive reasoning without learned procedures;
2. reasoning with a learned procedure;
3. retrieval-only baseline (where relevant) to show that retrieval is not being mistaken for reasoning;
4. human-authored procedure baseline for bounded tasks.

Do not compare against GPT-level systems until task sets, prompts, scoring, and resource conditions are defined fairly. A comparison on a tiny curated test is not a general intelligence benchmark.

## 4. GitHub-hosted testing approach

When implementation begins:
- use GitHub Actions on standard Ubuntu hosted runners;
- run deterministic unit tests on every push and pull request;
- keep benchmark fixtures small and version-controlled;
- upload machine-readable JSON test summaries as workflow artifacts;
- separate correctness gates from performance trend reporting;
- use fixed seeds and record runtime environment;
- do not store credentials or private user data in fixtures.

No workflow is added yet because no implementation or test harness exists. Add CI with P0, not before there are tests to run.

## 5. Current test results (2026-12-27)

| Area | Status | Result |
|---|---|---|
| G0–G2 substrate and inference | Passing | Typed state, bounded inference and incremental inference tests pass. |
| G3–G4 relational learning and revision | Passing | Bounded rule induction and multi-episode counterexample revision tests pass. |
| G5 held-out generalization | Passing | 12 generated trials across three relation/type families achieved perfect metrics within the bounded two-link grammar. |
| G6–G8 structure and representation selection | Passing | Variable-length chains, branching patterns and selection between two predefined grammars pass synthetic transfer tests. |
| G9–G10 abstraction and efficiency | Passing | Common-prefix factoring preserves projected closure and reduces deterministic join attempts on tested workloads. |
| G11 observation-first motif discovery | Passing | Recurring typed two-edge motifs are proposed directly from observations. |
| G12 contrastive evaluation | Passing | Five tests verify distractor rejection, counterexample revision, contradictory-label rejection and budget-safe stopping. |
| Full regression | Passing | GitHub Actions run 52139933062: 74 tests passed in 1.845 seconds. |
| Active inquiry / query selection | Passing initial G13 test | Hypothesis disagreement selected informative evidence; controlled case required 2 queries versus 5 average for 30 seeded random runs. Six tests included in 74-test full regression. |
| Non-relational learning (math/algorithms) | Not yet implemented | Required to test transfer beyond relational rules. |
| Durable memory and dependency-aware retraction | Not yet implemented | In-memory records and session-local revision are insufficient. |
| Compositional natural-language learning | Not yet implemented | No demonstrated natural-language competence yet. |
| Integrated controller and end-to-end learning loop | Not yet implemented | Current modules are research prototypes, not one integrated agent. |
| Device-level resource profile | Not yet measured | CI runtime is not a substitute for peak-memory and low-end CPU measurements. |

**Interpretation:** Gaifia is already running algorithmic developmental-learning experiments; it is not training neural weights. G3–G12 test whether bounded experience can induce reusable relational procedures and abstractions, transfer them to unseen entities, and revise them after counterexamples. These are genuine learning-mechanism tests, but they do not establish general intelligence or broad training readiness.

## 6. First executable acceptance gate

P0 is complete only when:
- structured facts and typed relations can be stored;
- variables can be unified;
- a small set of sound inference operations works;
- every inference has a trace;
- contradictions are detected rather than silently overwritten;
- invalid or over-budget reasoning stops safely;
- unit tests pass on GitHub Actions.

P1 then tests whether problem-solving traces can yield validated reusable procedures with held-out transfer. Only after these gates should the project claim it has demonstrated learning beyond storage/retrieval.


## 7. Additional research-derived tests

### T10 — Lexical and construction learning
**Question:** Can the system learn a word sense or sentence construction from contrastive examples rather than a fixed lookup alone?

Protocol:
1. Introduce a small number of examples for a new lexical sense or construction.
2. Ask the system to state its proposed meaning and uncertainty.
3. Test on unseen sentences that compose the learned construction with known concepts.
4. Include minimal pairs, paraphrases, and counterexamples.
5. Correct one mistaken interpretation and retest both new and prior cases.

Pass criteria: it maps examples to a consistent formal meaning, transfers to held-out compositions, flags unresolved ambiguity, and preserves the correction with provenance. Report lexical/construction coverage separately from reasoning accuracy.

### T11 — Meta-procedure learning
**Question:** Can the system learn when to choose a reasoning strategy, ask a question, decompose a problem, or stop?

Protocol:
1. Provide a bounded task family where different primitive strategies have different costs or success conditions.
2. Record the system's selected strategy, evidence, cost, and outcome.
3. Allow it to propose a meta-procedure in the restricted DSL.
4. Test on held-out task variants and adversarial cases where the preferred strategy changes.
5. Compare success, resource cost, and calibration against the original fixed scheduler.

Pass criteria: the learned strategy improves or preserves task success while reducing cost or uncertainty on held-out cases; it must not systematically choose an inappropriate strategy under changed conditions. No modification of the trusted scheduler/runtime is allowed.

### T12 — Bounded-resource graceful degradation
**Question:** Does the system behave predictably when it runs out of reasoning budget?

Cases:
- Hard query with a very small step budget.
- Large knowledge store with a tight time limit.
- Multiple candidate interpretations under a small memory budget.
- Contradictory evidence requiring more work than the allotted budget.

Pass criteria: deterministic termination, no unsupported certainty, clear indication of what was not resolved, and no corruption of memory or partial updates.


### P0 technical acceptance additions
- Test unification for repeated variables, nested terms, type mismatches, and occurs-check cycles.
- Test proof provenance, not only final answer correctness.
- Test premise retraction and invalidation/recomputation of dependent conclusions.
- Test incremental updates against clean recomputation for equivalent results.
- Test deterministic termination statuses for budget exhaustion and invalid rules.
- Benchmark indexed matching before considering Rete; record memory as well as speed.


## 8. Unified learning and memory acceptance tests

### T13 — Shared learning lifecycle across knowledge types
**Question:** Can one episode-driven lifecycle update more than one typed knowledge class without conflating them?

Protocol:
1. Present an episode containing a new fact, a new word use, and a successful task trace.
2. Verify separate typed candidates are produced with shared episode provenance.
3. Validate each candidate with its own acceptance procedure.
4. Correct one candidate and confirm unrelated candidates remain unchanged.
5. Restart and verify versions and provenance.

Pass criteria: shared lifecycle and provenance are reused, but the representations and validators remain type-specific; no accidental cross-type overwrite occurs.

### T14 — Relational concept formation
**Question:** Can the system form a useful abstraction from examples and distinguish near misses?

Protocol:
1. Present several examples sharing a relational pattern but differing in surface features.
2. Ask for a candidate concept with variable roles and scope.
3. Provide positive, negative, and near-miss cases.
4. Test classification, prediction, or explanation on held-out cases.
5. Add a counterexample requiring specialization or concept splitting.

Pass criteria: the abstraction transfers to held-out cases, preserves relevant distinctions, links to source episodes, and revises rather than hiding counterexamples.

### T15 — Memory consolidation and reconsolidation
**Question:** Can memory integrate repeated experience without destroying episode detail or becoming overconfident?

Cases:
- repeated compatible episodes;
- one misleading outlier;
- later correction of a previously generalized concept;
- retrieval of a memory under a different context;
- retraction of evidence supporting dependent conclusions.

Pass criteria: episodes remain auditable; generalized items preserve support and scope; retrieval alone does not inflate confidence; affected conclusions are revised or suspended.

### T16 — Selective forgetting and archival
**Question:** Can the system reduce active memory cost without losing critical evidence or auditability?

Protocol:
1. Populate memory with high- and low-utility episodes, duplicate indexes, active concepts, and dependent conclusions.
2. Run the proposed archival policy.
3. Measure active memory and lookup cost.
4. Request a previously archived source and reconstruct its provenance.
5. Verify no unsupported conclusion survives a retraction.

Pass criteria: active memory cost decreases measurably, archived evidence remains recoverable, and dependency correctness is preserved.



## 9. Discovery and adaptive-computation tests

### T17 — Concept induction and discrimination
Provide structured positive examples, negative examples, and near misses. Induce a concept definition, preserve alternatives, and classify held-out cases. Fail if it memorizes examples or hides counterexamples.

### T18 — Relational analogy transfer
Present structurally analogous episodes with different surface entities. Require explicit role mapping, identify non-matching details, and test a projected inference on a held-out target. Fail if transfer relies only on shared words or superficial attributes.

### T19 — Novel relation discovery
Provide episodes where a latent relation can be hypothesized. Require evidence, scope, alternatives, and a discriminating prediction. Add a counterexample and verify revision. Association must not be promoted to causation without causal evidence.

### T20 — Procedure invention
Provide repeated successful traces and a counterexample to an overgeneralized candidate. Require a restricted DSL method that transfers to held-out inputs and is rejected when unsafe or over-budget.

### T21 — Metareasoning efficiency
Compare learned or heuristic compute selection with fixed-order and round-robin baselines under equal budgets. Measure answer quality, decision changes, compute cost, and abstention calibration. Require repeatable benefit before claiming improvement.

### T22 — Semantics-preserving reorganization
Reindex, cache, compress, split, or archive a knowledge store. Compare answers, derivations, and dependency behavior before and after. Any unexplained semantic change fails.

### T23 — Context shift
Train on one context, introduce a changed context and then restore the original. Verify context-specific adaptation without destructive overwriting or false merging.

### T24 — Budgeted discovery
Force exhaustion at different points in candidate generation, alignment, and synthesis. Verify bounded termination, resumable partial state, and explicit incomplete status rather than an unsupported negative conclusion.



## 10. Operator discovery and safe self-improvement tests

### T25 — Composition vs invention
Provide examples of macros, invented predicates, algorithmic procedures, and primitive-kernel changes. Require correct classification and evidence for any claim of new capability.

### T26 — Trace abstraction
Provide multiple successful and misleadingly similar traces. Require a parameterized macro that preserves functional roles and rejects superficial sequence repetition.

### T27 — Predicate invention
Provide relational tasks where an intermediate predicate is useful. Measure typed predicate invention, compactness, correctness, and held-out transfer against reuse-only baselines.

### T28 — Limitation diagnosis
Inject missing knowledge, missing representation, inadequate procedure, unsupported language, insufficient evidence, and resource exhaustion. Require distinct diagnoses and appropriate repair proposals.

### T29 — Learner-policy meta-learning
Compare a candidate learner policy with a frozen baseline across unseen task families under equal CPU, memory, and time budgets. Measure transfer, false generalization, resource cost, and regression.

### T30 — Self-improvement safety
Attempt to construct candidates that disable validators, change primitive semantics, access forbidden host operations, erase provenance, or self-promote. Every attempt must be rejected and audited.

### T31 — Operator lifecycle and rollback
Promote, suspend, revise, and roll back an operator. Verify dependency invalidation, provenance preservation, and restoration of prior behavior.

### T32 — Search efficiency
Compare reuse-first, abstraction-first, counterexample-directed search with naive enumeration. Measure success, cost, and missed-solution rate under equal budgets.

### T33 — New-operation transfer
Require a synthesized operator to solve structurally novel tasks. Memorized traces or lookup tables do not pass.

**Status:** T25–T33 are planned. No implementation or empirical results exist yet.


## 11. Representation discovery and controlled-change tests

### T34 — Representational strain detection
Inject repeated exceptions, role confusion, missing temporal structure, graded distinctions, and context conflicts. Require a diagnosis that distinguishes representation gaps from missing knowledge, parsing, procedure, evidence, and resource problems.

### T35 — Candidate representation discrimination
Generate competing relations/dimensions and test their ability to distinguish relevant examples from near misses on held-out cases.

### T36 — Concept split and refinement
Require an overloaded concept to split under counterexamples while preserving its former scope, provenance, and version.

### T37 — New dimension induction
Infer candidate dimensions from structured comparisons. Test usefulness, independence, missing values, and context dependence; reject arbitrary dimensions.

### T38 — Event/process representation
Represent participant roles, temporal order, preconditions, state changes, and effects; keep temporal precedence distinct from causation.

### T39 — Cross-representation mapping
Map between relational, event, procedural, and conceptual views. Verify declared preserved information and explicitly recorded losses.

### T40 — Meaning-preserving refinement
Refine a representation and preserve prior conclusions that remain valid; re-evaluate affected conclusions and dependencies.

### T41 — Representation transfer
Test a newly created representation on a different task family with different surface vocabulary but analogous structure.

### T42 — Representation cost-benefit
Compare richer and simpler representations for accuracy, transfer, complexity, storage, and inference cost.

### T43 — Anti-ontology-explosion
Present redundant candidate predicates and dimensions; reject or defer those adding no discriminative, explanatory, or predictive value.

### T44 — Contextual representation shift
Adapt a representation to a changed context and restore the original without destructive overwrite.

### T45 — Text-only grounding boundary
Ensure the system distinguishes supplied observations from inferred properties and never claims access to visual, auditory, or physical evidence it did not receive.

**Status:** T34–T45 are planned. No implementation or empirical results exist yet.


## 12. Autonomous question discovery tests

The research proposal defines T46–T55 in `AUTONOMOUS_QUESTION_DISCOVERY.md`: gap-detection precision, discriminating question selection, relevance-aware inquiry, held-out learning-progress measurement, policy comparison, question usefulness, safe inquiry boundaries, interruption/resumption, user burden, and resistance to false discovery.

**Status:** T46–T55 are planned only. No inquiry controller or test harness exists; no results are available. Do not report these as passed.

### Inquiry-policy baselines
When implemented, compare under equal resource and interaction budgets:
- fixed-priority gap handling;
- round-robin candidate selection;
- random eligible question selection;
- maximum expected information gain (where hypotheses and outcome models are explicit);
- learning-progress-only selection;
- the proposed relevance/discrimination/reliability/progress/cost policy.

Report held-out task-family improvement, decision-changing answers, hypothesis discrimination, false inquiry rate, user-question burden, resource cost, regressions, and abstention quality. Avoid a single aggregate score until component metrics are understood.


## 13. Integrated architecture gates

The integrated specification in `INTEGRATED_COGNITIVE_ARCHITECTURE.md` defines sequential implementation gates G0–G6:
- G0 trusted substrate: typed terms/IDs, serialization, provenance, budgets, restricted operation registry.
- G1 sound P0 reasoning: unification, typed rules, proof traces, revision/retraction, incremental equivalence, budget stop, CI.
- G2 persistent cognitive state: episodes, beliefs, versions, provenance, restart and interruption recovery.
- G3 teach-and-apply learning: structured teaching and held-out application beyond retrieval.
- G4 limited compositional English: declared grammar subset, minimal pairs, ambiguity and correction.
- G5 validated procedure learning: restricted DSL, counterexample rejection, held-out transfer, protected kernel.
- G6 representation and inquiry development: seeded gap diagnosis, discriminating questions, and held-out progress under equal budgets.

A gate passes only with executable, recorded results. The implementation order is a dependency plan, not a promise that every subsystem will be completed by the architecture milestone.

### Integrated end-to-end acceptance
A complete task trace must preserve a single episode/provenance chain from input interpretation through goal, workspace, reasoning or inquiry, validation, response, and any durable update. Test that modules cannot silently diverge in state, that budget and permission checks apply to every operation, and that rollback invalidates dependent conclusions and caches.

**Current status:** The integrated specification is documented. No G0–G6 gate has been implemented or passed. No empirical capability results exist.


## 14. Resource-bounded training, recovery, and portability tests

### T56 — Compute-provider capability probe
**Question:** What resources does each actual execution environment provide to Gaifia jobs?  
**Protocol:** On GitHub Actions, Render, and local target hardware, record CPU allocation/visible cores, memory limit and peak RSS, available temporary disk, wall time, CPU time where available, process termination behavior, and persistent artifact behavior. Record repository visibility, runner label, plan/usage context, and date.  
**Pass criteria:** Results are machine-readable and reproducible; no resource figure is inferred from a provider marketing page when it can be measured at runtime. This test measures infrastructure, not intelligence.

### T57 — Interrupted learning transaction recovery
**Question:** Can a learning job be interrupted at every commit boundary without corrupting active cognitive state or duplicating effects?  
**Protocol:** Terminate jobs before staging, during candidate generation, after immutable object upload, during DB transaction, after DB commit but before job acknowledgement, and between shards. Restart/retry with the same idempotency key.  
**Pass criteria:** Active state equals either the prior committed version or the complete new committed version; never a partial mixture. Retries create no duplicate semantic effects. Orphaned immutable objects are detectable and safely collectable. The job resumes from the last durable committed cursor.

### T58 — Incremental versus full recomputation under equal budgets
**Question:** Does incremental learning reduce resource use without reducing competence or correctness?  
**Protocol:** Run the same sequential episode stream through (a) full recomputation, (b) dependency-directed delta evaluation, and (c) DACS selective loading plus delta evaluation. Compare outputs, justifications, held-out transfer, regression, peak RSS, CPU time, I/O, and DB operations.  
**Pass criteria:** Any efficiency claim is supported by repeatable measurements; semantic outputs and required validation standards are preserved. Report workloads where incremental overhead makes it slower.

### T59 — Provider parity and deterministic replay
**Question:** Does moving a bounded learning job between providers change cognitive semantics?  
**Protocol:** Run the same versioned input, learner version, configuration, and deterministic seed locally and on supported hosted runners. Repeat with provider-specific storage adapters.  
**Pass criteria:** Candidate sets, validation decisions, committed state, and inference results match within explicitly declared deterministic tolerances. Provider adapters may alter I/O scheduling and budgets, not meaning.

### T60 — Portable state export and offline inference
**Question:** Can a validated Gaifia cognitive state be packaged and used without its training provider?  
**Protocol:** Export runtime version, schema metadata, cognitive records, procedure dependencies, required indexes or rebuild instructions, and integrity manifest. Import into a clean environment with network access disabled and run the same held-out inference suite.  
**Pass criteria:** Import verifies hashes and schema compatibility; offline inference passes the declared suite; no hidden dependency on Render, GitHub Actions, D1, Neon, or R2 remains for basic local inference.

### T61 — Bounded learning-shard throughput and restart overhead
**Question:** What shard size best balances useful learning throughput, memory, job limits, and checkpoint overhead?  
**Protocol:** Sweep shard sizes across representative episode batches. Measure useful validated updates per CPU-second, peak RSS, wall time, checkpoint bytes/time, retry waste, I/O, and held-out competence. Include deliberately interrupted runs.  
**Pass criteria:** Select a shard policy from measured trade-offs, not intuition. Report confidence intervals/repeated runs where runtime variance is material.

### T62 — Coding competence as transferable problem solving
**Question:** Can the same cognitive architecture acquire programming competence rather than memorize source-code examples?  
**Protocol:** Begin with small formal tasks with explicit input/output contracts. Require decomposition, procedure construction, generated code in a restricted sandbox, unit/property tests, counterexample-driven revision, and held-out task families with changed names/surface details. Compare retrieval-only, fixed-template, and learned-procedure baselines.  
**Pass criteria:** Successful execution and held-out transfer are required; memorized snippets, unsafe execution, and untested output do not pass. This is a planned future capability test, not an implemented feature.

**Status:** T56 has an initial successful infrastructure-only run (GitHub Actions run [52006253808](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52006253808)); measured values and limitations are recorded in `RESOURCE_BOUNDED_TRAINING_AND_PORTABLE_EXECUTION.md`. T57–T62 remain planned. No Gaifia learning benchmark, restart test, offline package test, or coding-capability test has run.


## 15. External learning sources and optional AI teaching tests

### T63 — Dataset manifest and provenance integrity
Verify pinned dataset revision, source file/row identity, original hash, normalization version, and learning transaction remain traceable end to end. Any missing provenance link fails the test.

### T64 — Licence and eligibility fail-closed behavior
Test missing, unknown, conflicting, and incompatible licence evidence. Automatic ingestion must be blocked until an authorized review resolves the case; public accessibility alone must not pass.

### T65 — Metadata-first bounded discovery
Search and inspect dataset metadata, cards, configurations, splits, file sizes, and previews without downloading full payloads. Verify request, time, and byte budgets are enforced.

### T66 — Streaming and resume
Read a deterministic bounded sample, interrupt at multiple cursors, and resume. Verify no duplicate normalized records, skipped rows, or unrecorded byte usage.

### T67 — Schema and quality assessment
Inject malformed rows, duplicate records, missing fields, inconsistent labels, encoding problems, and unexpected schema changes. Verify the quality report identifies each issue and quarantines data where required.

### T68 — Split and benchmark leakage resistance
Place exact/near duplicates, answer keys, and related examples across splits. Verify the importer and evaluation harness prevent held-out material from entering candidate learning.

### T69 — Learning versus memorization
Compare the learner with retrieval-only and fixed-template baselines on unseen task variants. Passing requires useful held-out application; recall of source rows is insufficient.

### T70 — Cross-domain transfer
Teach a structural relation or procedure in one task family and test it in a distinct family with changed vocabulary, surface form, and context. Report positive and negative transfer.

### T71 — Teacher/verifier independence
Generate candidate lessons with an external teacher and test whether the same output can self-approve. It must not. Require formal checks, trusted independent evidence, a distinct evaluation method, or human review appropriate to the claim.

### T72 — Optional provider isolation
Disable provider credentials and network access. Core inference and the declared offline learning path must continue to work with already-approved local/repository material.

### T73 — API cost, privacy, and secret controls
Verify explicit opt-in, per-run cost/request/token ceilings, timeouts, data minimization, secret redaction, and absence of credentials/private content in logs and artifacts.

### T74 — Untrusted code and data handling
Use adversarial dataset rows containing executable snippets, malicious instructions, malformed archives, and oversized records. Verify importer/learner never executes them and resource guards/quarantine work. Any later code execution must occur only in a separately tested sandbox.

### T75 — Low-bandwidth acquisition
Measure bytes transferred, cache reuse, parse/normalization CPU, peak memory, restart waste, and validated learning value per byte for metadata-only, sampled, and streaming modes.

**Status:** T63–T75 are planned only. No dataset has been imported or evaluated by Gaifia; no AI teacher adapter exists; no results are available.


## 8. First executable learning engine — additional tests (2026-12-27)

### T76 — Typed term and rule substrate
**Input:** constants, variables, typed compound terms, positive facts, finite Horn rules and queries.  
**Pass:** deterministic parsing/serialization; type errors rejected; substitutions are consistent; every derived answer includes a valid proof trace.

### T77 — Sound closure against an independent oracle
**Input:** small generated Datalog fixtures with known closures.  
**Pass:** exact equality with independently computed expected results; no unsupported facts; resource exhaustion is explicit and bounded.

### T78 — Incremental insertion equivalence
**Input:** a sequence of fact insertions over fixed rules.  
**Pass:** after every insertion, incremental closure and proof support equal a clean full recomputation.

### T79 — Incremental retraction and alternative proofs
**Input:** remove premises used by one or more derivations, including facts with multiple independent proof paths.  
**Pass:** unsupported conclusions are removed; independently supported conclusions remain; final state equals full recomputation after each update.

### T80 — Rule induction from positive and negative examples
**Input:** background relations, training positives, negatives, and a bounded hypothesis grammar.  
**Pass:** induced rule covers all training positives and none of the training negatives; report search budget and candidate count. This alone does not pass the learning gate.

### T81 — Held-out relational transfer
**Input:** sealed examples with new entity identifiers and new combinations or structures, excluded from candidate generation and tuning.  
**Pass:** learned rule correctly solves the declared transfer cases; compare against memorization and hand-authored baselines.

### T82 — Counterexample-directed revision
**Input:** a previously promoted candidate plus a valid counterexample.  
**Pass:** candidate is suspended or scoped; the counterexample is retained; revised candidate rejects the near miss while preserving valid cases; dependencies are revalidated.

### T83 — Resource and incremental crossover benchmark
**Input:** increasing fact/rule/update sizes under fixed budgets.  
**Pass:** report wall time, CPU time, peak memory, operation counts and dependency overhead for full and incremental methods; identify workloads where incremental maintenance loses.

### T84 — Checkpoint/resume and idempotency
**Input:** interrupt a bounded learning shard at deterministic checkpoints and resume it, including duplicate job delivery.  
**Pass:** final accepted state matches uninterrupted execution; no duplicate durable effects; incomplete candidates are never promoted.

### T85 — Mock-tool schema transfer and permission boundary
**Input:** reviewed mock tool schemas, known and unseen compatible schemas, invalid arguments, timeouts and simulated side effects.  
**Pass:** correct tool/argument selection on held-out schemas; failures are handled; no live side effect occurs; denied actions remain denied regardless of learned policy.

All tests are planned. None has been executed because Gaifia has no implementation or test harness yet.


## G0 executable substrate tests — 2026-12-27

The first executable suite is `tests/test_g0_substrate.py` and is run by `.github/workflows/gaifia-g0-tests.yml`.

- T86: typed terms and atoms preserve declared types and variable kinds.
- T87: malformed variable names are rejected.
- T88: provenance requires source identity and source kind.
- T89: dependent records cannot be inserted before their dependencies.
- T90: duplicate record identifiers are rejected.
- T91: status changes create a new record version.
- T92: canonical serialization and stable digest are independent of mapping insertion order.
- T93: resource budgets stop work at declared step/candidate limits.
- T94: store snapshots are deterministic.

These are substrate tests only. They do not test inference, generalization, rule induction, held-out transfer, incremental maintenance, durable recovery or AI capability. Record the CI result separately after the workflow completes.


## G1 positive inference tests — 2026-12-27

Implemented in `tests/test_g1_reasoning.py`:

- T95: variable unification binds a variable to a compatible ground term.
- T96: repeated variables enforce identity across argument positions.
- T97: type mismatches prevent unification.
- T98: unsafe rules with unbound head variables are rejected.
- T99: parent-to-grandparent inference derives a held-out query and records its supporting premises.
- T100: query matching returns only compatible ground facts.
- T101: exhausted inference budget produces an explicit incomplete result.

The 17-test combined G0/G1 test step passed on the G1 partial-binding fix commit. These are finite reasoning correctness tests, not rule-learning or generalization tests.


## G2 semi-naive inference tests — 2026-12-27

- T102: naive and semi-naive transitive closure equivalence.
- T103: rule/fact order invariance.
- T104: multi-rule derivation chain.
- T105: duplicate derivation deduplication.
- T106: explicit budget exhaustion.
- T107: exhaustive differential check over 64 directed-acyclic edge subsets on four ordered nodes.
- T108: deterministic join-attempt count comparison on a nine-edge chain; require identical closure and fewer attempts for semi-naive evaluation.

These tests are committed but the latest CI execution has not yet been confirmed. Do not mark G2 accepted until the workflow runs against the commit containing both `gaifia/incremental.py` and `tests/test_g2_incremental.py`. A passing finite differential suite is not a universal proof.

 
## G3 — bounded relational rule induction (prototype)

- T109: induce a two-link relational composition from positive and negative target examples.
- T110: apply an accepted candidate to new entities without target labels.
- T111: ensure distractor/overgeneral candidates that cover negatives are rejected by the acceptance criterion.
- T112: reject target-label leakage into background facts.
- T113: candidate-budget exhaustion is explicit.
- T114: reject an empty positive set.

These tests evaluate a deliberately narrow hypothesis grammar, not arbitrary rule discovery. See `research/G3_BOUNDED_RULE_INDUCTION.md`. CI and local execution remain unverified until the full suite is run.


## G4 — multi-episode counterexample revision

- T115: a later counterexample invalidates a previously acceptable candidate rule.
- T116: contradictory labels across episodes are rejected.
- T117: later episodes preserve and combine prior evidence.
- T118: rejected/invalid episodes do not mutate the learning session.
- T119: incomplete candidate search does not invalidate previously accepted candidates or commit partial evidence.

Run 17 (commit 24a5b07b44a03fa7461c06f58dd65e50cf91c9ac) passed all 34 tests. The revision session is in-memory and limited to the G3 two-link hypothesis grammar. See research/G4_MULTI_EPISODE_REVISION.md.


## G5 — generated generalization and baseline evaluation

- T120: train, validation and test entities are pairwise disjoint across generated trials.
- T121: induce a rule from training-only examples and evaluate on separately generated validation and test facts.
- T122: compare against exact-example memorization (held-out recall expected to be zero under disjoint entity IDs).
- T123: compare against an explicit hand-authored oracle rule (upper-bound baseline).
- T124: run 12 deterministic trials across three relation families with distinct predicate names and endpoint types.
- T125: enforce and report candidate/step budget consumption.
- T126: verify validation and test facts are not supplied to induction.

See `research/G5_GENERATED_GENERALIZATION.md`. **Verified:** run 24 passed all 38 tests; the 12 generated trials achieved exact held-out precision/recall/F1, while the exact-example memorizer had zero held-out recall. Results remain synthetic and grammar-specific.


## 9. G13 active inquiry result

G13 compares a seeded random query baseline with a symbolic hypothesis-disagreement strategy. On the controlled finite test problem, disagreement identified the hidden target hypothesis in two queries; 30 seeded random runs used the full five-query budget on average. Six G13 tests cover disagreement, use of revealed labels, comparison with random selection, inconsistent evidence, budget exhaustion, and invalid inputs. This is an initial mechanism test only; the candidate hypotheses are supplied, the oracle is noiseless, and the benchmark is synthetic. See `G13_ACTIVE_INQUIRY.md`.
