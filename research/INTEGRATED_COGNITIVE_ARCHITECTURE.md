# Integrated Cognitive Architecture Specification

**Date:** 2026-12-26  
**Status:** Integrated architecture specification; research-derived proposal, not implemented or empirically validated.  
**Scope:** Unify the current Gaifia research into one coherent, resource-bounded, text-first developmental cognitive system.

## 1. Executive architecture decision

Gaifia is proposed as a **resource-bounded developmental symbolic cognitive system**. It is not a collection of independent chat, reasoning, memory, curiosity, and self-improvement agents. It is one system with a shared cognitive state, one task-control loop, a protected execution kernel, and a developmental layer that can add validated knowledge, representations, and procedures.

The architecture has two kinds of change:

- **State development:** acquire, revise, consolidate, and selectively archive knowledge and experience.
- **Competence development:** construct and validate reusable procedures, meta-procedures, and representational distinctions.

Both are driven by a common experience-to-competence lifecycle and share provenance, versioning, dependency tracking, resource accounting, and regression evaluation.

This design does not establish that symbolic methods will achieve broad human-level language understanding. It defines a testable route to a limited system whose capabilities can grow through experience without pretrained model weights.

## 2. Non-negotiable constraints and invariants

1. No pretrained model weights, neural networks, Transformers, external LLM APIs, or large model downloads in the core.
2. CPU-first and bounded memory/time; every potentially expanding computation has explicit limits.
3. One shared cognitive state and scheduler; components are services/functions over common typed records, not separate personalities or brains.
4. No claim that imported text equals learned competence.
5. Every belief, abstraction, procedure, and representation change has provenance, scope, version, and status.
6. Candidate changes are provisional until validated against counterexamples, held-out tasks, and regression suites appropriate to their type.
7. The trusted kernel, permission boundary, validators, and audit trail cannot be rewritten by learned procedures.
8. No arbitrary generated host-language code execution.
9. No autonomous external access or real-world side effects by default. Explicit, scoped authorization is required for any future external channel.
10. Ambiguity, missing evidence, conflicts, and budget exhaustion are first-class outcomes.
11. Text-only inputs do not provide visual, auditory, or physical grounding; Gaifia must not claim observations it did not receive.
12. All performance and capability claims must be reproducible and tied to declared task coverage.

## 3. System boundary and top-level structure

```text
              USER / TEACHING / TEXT / APPROVED INPUT
                              |
                              v
                 [1] INPUT & LANGUAGE FRONT END
             tokenization, grammar, meaning candidates
                              |
                              v
                 [2] TASK / GOAL INTERPRETATION
          intent, constraints, context, success conditions
                              |
                              v
                 [3] COGNITIVE WORKSPACE
        goal stack, assumptions, candidates, partial results
                              |
                              v
                [4] COGNITIVE CONTROL & SCHEDULER
       choose: answer / infer / ask / investigate / learn / stop
             /             |              |             \
            v              v              v              v
       [5] REASON       [6] INQUIRY    [7] LEARNER    [8] LANGUAGE
       ENGINE           CONTROLLER     & DISCOVERY    REALIZER
            \              |              |             /
             \             |              |            /
              +-------------+--------------+-----------+
                              |
                              v
                 [9] VALIDATION & BELIEF REVISION
          evidence, counterexamples, tests, dependency impact
                              |
                              v
                 [10] MEMORY / KNOWLEDGE STATE
      episodes, concepts, beliefs, procedures, representations
                              |
                              v
                 [11] CONSOLIDATION & MONITORING
       version, promote, defer, suspend, archive, rollback
                              |
                              +---- feedback to workspace/control

    Cross-cutting protected services:
    - typed primitive kernel and restricted DSL interpreter
    - provenance/version/dependency service
    - resource and permission enforcement
    - deterministic audit/event log
    - test harness and benchmark registry
```

The diagram is a logical architecture, not a requirement for separate processes or threads. Initial implementation should be a compact, single-process program with explicit module boundaries and deterministic data contracts.

## 4. Shared cognitive state

All modules read/write through typed interfaces over one authoritative state. No module keeps a private copy of truth that can diverge silently.

### 4.1 Core record families

| Record | Minimum contents | Purpose |
|---|---|---|
| Episode | input, task, context, interpretations, actions, intermediate trace, outcome, feedback, source, cost | Preserve a particular experience |
| Observation | content, modality, source, time/context, reliability notes, episode link | Separate received evidence from inference |
| Term/Entity | stable ID, type, attributes, context, provenance | Typed referents and objects |
| Proposition/Belief | structured content, polarity, quantification/modality/time, scope, support, conflicts, dependencies, version/status | Represent what is believed and why |
| Concept | definition/schema, roles, examples, counterexamples, dimensions, context, version | Reusable abstractions |
| Procedure | typed signature, preconditions, effects, DSL body, cost bounds, tests, dependencies, provenance, version/status | Validated reusable competence |
| Representation | schema/types/relations, mapping rules, preserved/lost information, version/status | Alternative structured views |
| Goal | desired outcome, constraints, priority/source, success criteria, deadline if supplied | Control task and inquiry selection |
| Inquiry | trigger, question, motivation, hypotheses, evidence channel, permissions, cost, status, outcome | Track what the system investigates |
| Justification | conclusion, premises/rules, derivation trace, dependency edges | Support revision and retraction |
| Budget | step/time/memory/candidate/depth/test limits and consumed amounts | Enforce resource bounds |
| Audit event | actor/module, operation, input/output IDs, versions, decision, timestamp, cost | Reconstruct system changes |

Records are linked by stable identifiers. The implementation may use a small embedded relational store or append-only log plus indexes; the storage choice remains open until prototypes compare simplicity, crash recovery, and memory cost. No external vector database is required.

### 4.2 Belief and candidate status

Use explicit statuses rather than a single undifferentiated confidence number:

- OBSERVED: directly supplied through an input channel.
- DERIVED: follows under declared inference rules from supported premises.
- HYPOTHESIS: plausible but not established.
- DISPUTED: incompatible supported candidates exist.
- UNKNOWN: insufficient evidence or no supported interpretation.
- REJECTED: failed a declared test or contradicted within its scope.
- SUPERSEDED: replaced by a newer scoped version but retained for audit.
- DEFERRED: investigation not completed, often due to budget or permission.

A later formal uncertainty model may refine this status system. Do not invent a universal probability formula prematurely.

## 5. Module contracts

### M1. Input and language front end

**Input:** raw text, explicit structured teaching forms, or authorized text sources.  
**Output:** one or more typed interpretation candidates with spans, lexical/construction references, ambiguity, and unsupported-fragment markers.

Responsibilities:
- minimal tokenizer and grammar;
- lexical/constructional interpretation;
- compositional mapping into propositions, events, questions, commands, and goals;
- coreference/discourse tracking within declared limits;
- preserve negation, quantifier scope, modality, tense/time, conditionals, and context where supported;
- distinguish quoted/user-asserted content from system inference.

It must not silently force ambiguous text into one parse. Unsupported constructions trigger clarification or an explicit unsupported status. Broad English coverage is a staged empirical goal, not a starting assumption.

### M2. Task and goal interpreter

**Input:** interpretation candidates and current conversation/workspace state.  
**Output:** goal record, constraints, success conditions, requested response type, and unresolved intent alternatives.

It separates requests to explain, answer, teach, correct, investigate, or perform an action. External actions remain unavailable unless a separate permission service grants a scoped capability.

### M3. Cognitive workspace

Bounded working state for the active task:
- active goal and subgoals;
- candidate interpretations and assumptions;
- relevant retrieved memories and their status;
- selected procedures and intermediate results;
- open contradictions/questions;
- current budget and remaining resources.

Workspace is ephemeral and task-scoped. Durable facts and reasoning traces must be committed to shared memory through explicit interfaces.

### M4. Cognitive control and scheduler

The single control loop decides the next internal operation. It is not a learned opaque policy in the first version.

Candidate actions:
- answer from supported evidence;
- run bounded deduction;
- perform analogy or concept comparison;
- ask the user for clarification/evidence;
- create a synthetic test;
- invoke a validated procedure;
- diagnose a failure;
- generate an inquiry;
- validate/consolidate a candidate update;
- abstain, defer, or stop.

Selection is deterministic in P0, with declared tie-breaking. Later policies may be learned and compared with frozen baselines. Every operation has a declared estimated cost and hard execution limit.

### M5. Reasoning engine

Initial capabilities:
- typed term construction and unification;
- positive Horn/Datalog-like rule inference;
- goal-directed and incremental evaluation under limits;
- proof/justification trace construction;
- contradiction detection and dependency-aware retraction;
- bounded decomposition and reuse of validated procedures.

Later, after baseline correctness:
- induction and abduction as provisional hypothesis generation;
- relational alignment and analogy;
- concept version-space refinement;
- causal hypothesis generation and discriminating tests;
- richer constraint and temporal reasoning.

Deduction must not be confused with induction, abduction, analogy, correlation, or causal proof. Every output identifies its inference status and support.

### M6. Inquiry controller

**Input:** actionable gaps, active goals, failures, representation strain, candidate hypotheses, and current permissions.  
**Output:** a ranked, bounded inquiry candidate or a decision to ask, defer, or stop.

Four motivations remain distinct:
- epistemic: learn what is true;
- instrumental: reduce uncertainty relevant to a goal;
- competence: discover which procedure works;
- representational: identify a missing distinction or structure.

Candidate selection considers relevance, discrimination between hypotheses, source reliability, expected held-out learning progress, decision impact, risk, interaction burden, and cost. Hard permission/resource filters run before ranking. Information gain or surprise alone is insufficient.

Initial inquiry is restricted to internal memory inspection, synthetic sandbox tests, and user-mediated questions. No autonomous web/filesystem/account access is part of P0/P1.

### M7. Learning and discovery subsystem

One shared lifecycle serves four typed targets:
1. declarative knowledge;
2. lexical/constructional knowledge;
3. procedural knowledge;
4. meta-procedural knowledge.

Lifecycle:
`capture episode -> interpret -> compare -> generate bounded candidates -> type-specific validation -> consolidate/reject/defer -> monitor use`

This is a lifelong operating cycle, not a one-time training phase. Gaifia must repeatedly **learn → unlearn → relearn → consolidate → apply → monitor** throughout its operational lifetime. New evidence is compared with active knowledge; contradicted or invalidated knowledge is explicitly revised, retracted or suspended; dependent conclusions and procedures are repaired or recomputed; relearning is validated against counterexamples and held-out evidence before durable promotion. Earlier versions, provenance, supporting evidence and the reason for each change remain inspectable and recoverable. Immediate acquisition may support provisional task use, but it must not bypass validation for durable mastery. Anti-forgetting and transfer checks run as part of this continuing cycle.

Candidate generators may include:
- relational comparison and anti-unification;
- positive/negative example discrimination and version-space refinement;
- concept generalization, specialization, splitting, merging, and relation invention;
- trace segmentation, abstraction, composition, and predicate invention;
- bounded DSL program synthesis;
- learner-policy and inquiry-policy proposal.

Each candidate must identify source evidence, scope, assumptions, counterexamples, dependencies, validation suite, expected transfer, and rollback route. Candidate generation is not promotion.

### M8. Language realizer

**Input:** supported answer meaning, confidence/status, proof/evidence references, and conversational context.  
**Output:** concise text that preserves the status and limits of the underlying result.

It may explain derivations, distinguish known from hypothesized, request a missing detail, or state inability. It must not embellish beyond the represented evidence. Initially, use deterministic templates and compositional realization for the supported language subset; expand only after evaluation.

### M9. Validation and belief revision

Central validation service dispatches to type-specific validators:
- belief/fact: source, scope, contradiction, support and derivation checks;
- concept: positive, negative, near-miss and held-out classification;
- language construction: minimal pairs and held-out composition;
- procedure: type/effect/termination/resource checks, replay, counterexamples, transfer and regression;
- representation: discrimination, information preservation/loss, cross-view mapping, and transfer;
- meta-policy: frozen-baseline comparison under equal budgets.

A failed candidate is rejected, narrowed, or retained as disputed. It is never silently promoted because it agrees with repeated training examples.

### M10. Memory and representation service

Memory is one provenance-aware state with logical views:
- working;
- episodic;
- semantic/conceptual;
- procedural;
- meta-procedural;
- lexical/constructional;
- inquiry and evidence history.

The authoritative memory is native to Gaifia's own cognitive state. Core storage, retrieval and recall must function locally without requiring an external database, vector service or RAG system. The embedded persistent store serializes access across processes with OS-backed file locks, refreshes state before operations, uses version-checked compare-and-swap for revision transitions, and durably flushes atomic replacement metadata where the platform supports it. The unified cognitive runtime exposes remember, recall, unlearn and relearn operations, and supplies relevant locally recalled memories as typed context to supported task operations. The Android Memory page exposes save, recall, correct/relearn and selective-retraction actions through the local Python bridge. The implementation may use embedded/local persistence, append-only records and indexes as internal storage mechanisms; these are implementation details of Gaifia's own memory, not external cognitive dependencies. External databases, retrieval services or reference stores may be connected as optional supporting aids for additional capacity, backup, search or source access, but loss or unavailability of those services must not prevent Gaifia from storing, retaining and recalling its core learned knowledge and experiences.

Representations are linked views, not separate brains:
- lexical/constructional;
- propositional/relational;
- event/process;
- causal/explanatory;
- procedural;
- conceptual-dimension;
- taxonomic;
- analogical;
- mathematical/constraint.

Only implement a view when a concrete task and test justify it. Transformations declare preserved information, lost detail, assumptions, ambiguity, source/target versions, and inverse mapping where possible. Source episodes and old versions remain recoverable.

### M11. Consolidation and monitoring

Consolidation links episodes, creates validated abstractions, updates indexes/dependencies, archives low-utility detail where safe, and reruns affected regressions. It does not delete evidence simply because a summary exists.

Monitor promoted items in later use. Counterexamples can suspend an operator, reopen a concept boundary, retract dependent conclusions, or trigger a new inquiry. Rollback restores prior versions and invalidates dependent caches/conclusions.

## 6. End-to-end operational cycle

### 6.1 Normal question-answer cycle

1. Receive text and record the episode/input provenance.
2. Generate supported language interpretations.
3. Resolve task intent and success criteria; ask if materially ambiguous.
4. Build bounded workspace and allocate budget.
5. Retrieve relevant records with status, scope, and provenance.
6. Scheduler chooses the cheapest sufficient supported action.
7. Reasoning engine computes a result and derivation trace, or reports unknown/conflict/budget exhaustion.
8. Validator checks support and inference status.
9. Language realizer communicates the result and limitations.
10. Record outcome/feedback as an episode; do not automatically generalize every response.

### 6.2 Teach-and-learn cycle

1. Parse explicit teaching content into observations and candidate meanings.
2. Preserve the original episode and source.
3. Compare candidate information with current beliefs and concepts.
4. Generate typed candidate updates, including conflicts and scope.
5. Validate consistency and source interpretation.
6. Commit supported observations; keep uncertain generalizations provisional.
7. Design held-out application tests where possible.
8. Promote a generalized concept only when it passes its type-specific criteria.
9. Monitor subsequent use and revise on counterexamples.

### 6.3 Failure-to-improvement cycle

1. Detect a failed prediction, task, proof, procedure, or interpretation.
2. Classify the likely limitation: knowledge, language, representation, procedure, evidence, context shift, or resource.
3. Generate a bounded set of repair hypotheses.
4. Inquiry controller chooses a discriminating test or asks the user.
5. Learning subsystem proposes a candidate update.
6. Validator checks counterexamples, held-out transfer, and regressions.
7. Consolidate, reject, defer, or ask for more evidence.
8. Record the result and measure whether competence improved.

### 6.4 Self-improvement cycle

1. Identify repeated trace structure or repeated failure.
2. Prefer reuse and composition of existing validated operators.
3. Propose a compact candidate in the restricted DSL.
4. Check types, effects, permissions, termination, and hard runtime guards.
5. Replay source traces and test positive, negative, near-miss, and held-out examples.
6. Compare against primitive solving and frozen baselines under equal budgets.
7. Promote as a versioned candidate only if declared gates pass.
8. Monitor, suspend, and rollback if later counterexamples appear.

No learned operator can change the trusted interpreter, permission checks, audit mechanism, or validators.

## 7. Restricted execution and permission model

The primitive kernel exposes a small typed operation set. The DSL may call only registered operations and validated procedures. It has:
- finite types and explicit signatures;
- bounded loops/recursion or no unbounded recursion in early versions;
- explicit read/write effects over Gaifia's own state;
- no arbitrary host-language evaluation;
- no unrestricted filesystem, network, process, device, or account calls;
- per-call step, depth, allocation, and wall-time limits.

Permission levels for future integrations:
- P0: internal in-memory computation and local Gaifia state only;
- P1: user-provided text and user-mediated clarification;
- P2: explicitly authorized read-only named source/resource;
- P3: explicitly approved write/action with exact target and operation, human confirmation immediately before execution.

P2/P3 are future extension points, not enabled initial capabilities. Permission is not inferred from a user's general interest or from an inquiry objective.

## 8. Resource-bounded control

Every task receives a budget vector:

`B = (steps, rule_firings, depth, candidates, graph_ops, synthesis_size, tests, memory, wall_time, interaction)`

Each module declares consumption and returns a structured result:
- COMPLETE;
- PARTIAL;
- UNKNOWN;
- CONFLICT;
- NEEDS_CLARIFICATION;
- BUDGET_EXHAUSTED;
- PERMISSION_REQUIRED;
- INVALID.

The scheduler can reserve budget for validation and final response rather than spending everything on candidate generation. Partial search state may be persisted for later resumption. Budget exhaustion must never be reported as proof that no solution exists.

Initial numeric limits are intentionally unset pending prototype profiling on GitHub CPU runners and target phone/laptop hardware.

## 9. Change management, provenance, and rollback

Every durable change is a transaction:
1. candidate created with unique ID;
2. source episode/evidence linked;
3. target object and current version recorded;
4. validator result stored;
5. dependencies enumerated;
6. accepted update committed as a new version, or rejected/deferred without overwriting;
7. dependent indexes/caches invalidated or rebuilt;
8. regression results attached;
9. rollback pointer retained.

The audit log records both successful and rejected candidates. Repetition of a claim does not increase its truth status unless it provides independent evidence.

## 10. Implementation architecture and dependency order

Build as a modular monolith first. Avoid distributed services, multi-agent orchestration, and premature concurrency. Proposed implementation layers:

**Layer A — Trusted substrate**
- typed identifiers and terms;
- deterministic serialization;
- budget accounting;
- append-only audit/provenance records;
- restricted operation registry and interpreter boundary.

**Layer B — P0 reasoning**
- unification and type checking;
- rule representation and indexed matching;
- bounded forward/backward inference;
- justification/dependency graph;
- contradiction and retraction;
- deterministic tests and CI.

**Layer C — Persistent cognitive state**
- episodes, observations, beliefs, contexts, versions;
- workspace and goal state;
- memory views and recovery after restart.

**Layer D — Learning**
- teach ingestion and candidate interpretation;
- shared learning lifecycle;
- concept/version-space learner;
- held-out transfer evaluation.

**Layer E — Language**
- supported English grammar and lexical constructions;
- semantic interpretation and realization;
- dialogue context and correction.

**Layer F — Procedure and representation development**
- trace capture and abstraction;
- restricted DSL;
- procedure synthesis and promotion;
- representational strain and controlled view changes.

**Layer G — Inquiry and adaptive control**
- gap detection;
- candidate question generation;
- relevance/discrimination/cost ranking;
- learning-progress instrumentation;
- meta-policy experiments against frozen baselines.

This is a dependency order, not a claim that language must wait entirely until all reasoning is complete. A minimal teach/test command grammar can be built early, while broader English support remains staged.

## 11. Initial implementation gates

### Gate G0 — Trusted substrate
Deterministic typed terms, IDs, serialization, budgets, provenance and restricted operation registry. No natural-language or learning claims.

### Gate G1 — Sound P0 reasoning
Unification, typed positive rules, derivation traces, contradiction handling, retraction, incremental-vs-clean equivalence, and safe budget stop. CI passes.

### Gate G2 — Persistent cognitive state
Episode/belief/procedure records survive restart; provenance and versions remain correct; interruption recovery works.

### Gate G3 — Teach-and-apply learning
A small structured teaching language updates typed knowledge and supports held-out application beyond verbatim retrieval.

### Gate G4 — Limited compositional English
Declared grammar subset passes minimal-pair, ambiguity, correction, and held-out composition tests.

### Gate G5 — Validated procedure learning
A restricted DSL candidate is induced from traces, rejected on counterexamples, and transferred to held-out tasks without kernel modification.

### Gate G6 — Representation and inquiry development
The system diagnoses seeded knowledge/procedure/representation gaps, selects useful discriminating questions, and shows held-out competence progress under equal budgets.

A gate passes only on recorded executable results. A written specification or green documentation check does not pass an AI capability gate.

## 12. Evaluation and reporting protocol

For every experiment, record:
- repository commit and executable version;
- hardware/runner, OS, runtime, and dependencies;
- dataset/fixture version and license/source;
- task family, splits, seeds, and budget;
- baseline and candidate configuration;
- correctness, transfer, regression, calibration/abstention;
- CPU time, peak memory, persistent storage, and interaction cost;
- failures, partial outcomes, and known limitations.

Separate:
- literature-supported mechanism;
- design proposal;
- implemented behavior;
- measured result;
- unresolved hypothesis.

Do not infer mobile suitability from GitHub runner results alone. Profile a representative phone and laptop before making device claims.

## 13. Open design decisions

Still to decide through small comparative prototypes:
- implementation language and build/runtime;
- canonical persistence format and transaction strategy;
- exact grammar formalism and supported English subset;
- belief revision and uncertainty semantics;
- DSL syntax and formal operational semantics;
- numeric resource budgets;
- minimum promotion criteria for each candidate type;
- storage/index structures and whether Rete-like matching is ever justified;
- benchmark task families and external evaluation sets;
- which, if any, bounded non-AI lexical resources can be used.

Do not delay P0 over speculative decisions that can be isolated behind interfaces. Choose the smallest reversible option, measure it, and revisit only when evidence demands.

## 14. Known limitations and explicit non-claims

This architecture does not yet solve:
- broad natural-language understanding from scratch;
- grounding words in vision, sound, touch, or physical action;
- open-ended scientific discovery;
- robust causal understanding from observational text alone;
- arbitrary algorithm invention;
- human-level general intelligence;
- guaranteed low memory or high speed on all phones.

Symbolic search, induction, and synthesis can still grow combinatorially. A small primitive kernel does not make computation free, and a growing procedure repertoire does not guarantee general intelligence. The project must earn every capability claim through held-out, reproducible tests.

## 15. Current status

- Research and component proposals: documented.
- Integrated architecture: specified in this document.
- Implementation: not started.
- GitHub Actions test harness: not yet added because there is no executable P0 implementation.
- Empirical capability results: none.
- Next engineering step: implement G0/G1 as a small isolated prototype, then measure and revise the design.

**This document is the integration baseline for the December 31, 2026 architecture milestone.**
