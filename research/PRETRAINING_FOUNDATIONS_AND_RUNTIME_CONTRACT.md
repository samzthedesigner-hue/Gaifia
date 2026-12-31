# Pre-Training Foundations and Runtime Contract

**Status:** Living architecture baseline; status ledger refreshed 2026-12-31. This is a design and verification contract, not evidence that all subsystems are implemented.
**Date:** 2026-12-28
**Applies to:** Gaifia's CPU-first, no-pretrained-weights, non-Transformer developmental intelligence programme.

## 1. The problem being corrected

A learning algorithm is not a complete AI system. Before any broad training run, the system needs a reliable way to receive experiences, represent them, identify what is being asked or taught, decide what computation to perform, execute it within resource limits, measure whether learning occurred, preserve useful state, and recover from errors.

Gaifia has an executable symbolic substrate and several narrow learning cycles. It does **not** yet have the complete front end, general task interpreter, curriculum ingestion pipeline, integrated cognitive controller, or broad competence needed to call it a trained assistant. The December 31 target must therefore be framed as a controlled first developmental-training launch, not the launch of a finished general AI.

## 2. Architecture decision: one cognitive runtime, not disconnected brains

Use one process and one authoritative cognitive state initially. Modules are typed services called by one controller; they are not separate agents with conflicting memories.

```
Input adapters
  text / structured teaching / approved files / later audio & vision
        |
  immutable raw episode + source/provenance
        |
  input normalization and modality-specific parsing
        |
  interpretation candidates + uncertainty + missing spans
        |
  task/goal frame: intent, desired outcome, constraints, context
        |
  bounded cognitive workspace
        |
  single cognitive controller and resource scheduler
        |
  operation selection: retrieve / infer / ask / investigate /
     learn / test / explain / use procedure / stop
        |
  shared compute kernel + representation services
        |
  candidate knowledge, concept, representation or procedure
        |
  independent validators + counterexamples + held-out transfer
        |
  transactional consolidation into shared memory
        |
  monitor future use; revise / suspend / retract / relearn
        |
  response realization + evidence/status + audit record
```

Every path uses the same identity, provenance, budget, versioning, and audit contracts. A modality adapter may be separate; the learned cognitive state and control loop are not.

## 3. What must exist before training

### F0 — Trusted execution and compute substrate
**Purpose:** define what it means to compute and guarantee that a run cannot consume unbounded resources.

Required:
- Typed values, entities, relations, events, constraints and immutable input records.
- A small deterministic primitive set: equality/unification, binding, relation lookup/join, graph traversal, arithmetic, ordering, aggregation, constraint checks, bounded recursion/iteration, and restricted procedure execution.
- A restricted intermediate representation / cognitive operation graph. Every operation declares inputs, outputs, preconditions, effects, dependencies and estimated cost.
- One interpreter/executor. No arbitrary generated Python or shell execution.
- Incremental/delta execution, dependency tracking, memoization keyed by exact state/version, cancellation and deterministic replay.
- Hard limits for steps, depth, candidates, records, wall time, memory, I/O and test execution. Budget exhaustion is a first-class deferred outcome.
- A capability boundary: learned procedures cannot modify the kernel, validators, permissions, scheduler limits or audit log.

**Acceptance:** same input, state version and seed produce the same result; budgets stop work before overrun; invalid operations cannot mutate active memory; crash/restart replay is deterministic.

### F1 — Input and training-experience pipeline
**Purpose:** turn data into trustworthy, learnable experiences rather than treating downloaded text as knowledge.

Pipeline:
1. Discover/catalogue a source without downloading its full contents.
2. Verify source identity, licence/terms, provenance, format, language, date and permitted use.
3. Reject or quarantine personal/sensitive data, malware/executable payloads, unsafe content outside policy, unknown rights, malformed files and contaminated benchmark/test material.
4. Stream or shard content under byte, record, CPU and memory limits; do not load entire corpora into RAM.
5. Decode format and normalize text/structure while retaining original offsets and immutable source references.
6. Segment into atomic examples, episodes, demonstrations, questions, explanations, observations or problem/solution traces. Preserve context needed to interpret each segment.
7. Deduplicate exact and near-duplicate content; group by source/work/author/problem family before splitting.
8. Annotate modality, language, domain, task type, difficulty, source quality, uncertainty, licence, split group and transformation history.
9. Produce a versioned manifest with hashes and deterministic split membership.
10. Send examples to the appropriate learner only after a schema/quality gate.

A dataset manifest is not a training example. A parsed sentence is not a learned concept. An episode is not competence until the system can apply what it extracted to new cases.

**Acceptance:** streaming works on bounded memory; malformed/duplicate/unknown-rights records are rejected or quarantined; train/validation/test groups cannot leak; every derived example points back to the exact source and transformation.

### F2 — Meaning and task-intention front end
**Purpose:** determine what the input means and what outcome is being requested, without pretending keyword matching is understanding.

The front end must produce a *set of interpretation candidates*, not one forced answer. Each candidate carries:
- speech act: ask, command/request, teach/inform, correct, evaluate, narrate, clarify or unknown;
- task family: answer, explain, solve, transform, create, plan, investigate, learn, compare, verify or act;
- entities, events, relations, arguments and unresolved references;
- desired outcome and success condition;
- constraints: scope, format, time, budget, safety, tools, permissions and exclusions;
- context references and evidence spans;
- polarity, negation, modality, tense/time, quantities and conditional scope;
- ambiguity, confidence basis, unsupported fragments and clarification needs.

Intent is inferred from composition, context, discourse, expected outcome and constraints—not a single keyword or a classifier label. The system distinguishes the user's stated goal from an inferred subgoal and never silently upgrades an explanation request into permission to act.

**Bootstrapping strategy:** before broad language competence, use an explicit structured teaching/task protocol and a small measured compositional language slice. The parser is scaffolding and must remain replaceable. It must abstain or ask when meaning is underdetermined. No general-English claim until a held-out natural-language evaluation supports it.

**Acceptance:** contrastive minimal pairs (negation, question vs command, quoted instruction, conditionals, scope, ambiguity, corrections and multi-turn references) produce correct frames or explicit abstentions; task success is judged by outcome, not by matching intent labels alone.

### F3 — Shared representations and grounding
**Purpose:** give the same experience multiple compatible views without creating separate specialist brains.

Initial linked views:
- lexical/constructional: word forms, senses, grammatical constructions;
- entity/relation: typed objects, properties and relations;
- event/process: participants, state changes, temporal order;
- mathematical/constraint: quantities, variables, equations, inequalities;
- causal/explanatory: candidate mechanisms and intervention predictions;
- procedural: executable restricted operation graphs;
- conceptual/taxonomic/analogical: dimensions, categories, similarities and differences.

Every transformation declares what it preserves, abstracts, assumes or loses. The source episode remains available. Grounding initially comes from supplied structured examples and text; audio, vision and physical grounding are future input adapters, not silently inferred from text.

**Acceptance:** cross-view transformations preserve required facts, expose information loss, and support a held-out task that requires changing representation.

### F4 — Cognitive workspace, memory and identity
**Purpose:** maintain continuity while separating transient reasoning from durable learning.

Logical memory views over one authoritative state:
- working: active goal, subgoals, assumptions, candidates and intermediate results;
- episodic: what was experienced, in what context, and what happened;
- semantic: concepts, facts, relations, definitions and belief status;
- procedural: validated methods and preconditions;
- lexical/constructional: word senses and composition patterns;
- meta-procedural: validated strategies for selecting or composing methods;
- inquiry/evidence: questions, sources, missingness, contradictions and outcomes.

Each record needs stable ID, type/schema, source, timestamp/context, scope, version, status, support/dependency links, access policy and audit trail. Contradictions are retained as disputes; forgetting is controlled supersession/archival/retraction, not erasure of evidence. Consolidation links and compresses while retaining source traces and rollback.

**Acceptance:** process restart, corruption detection, selective retraction, dependency invalidation, rollback, duplicate suppression and conflicting-source tests.

### F5 — Goal management and cognitive control
**Purpose:** choose what to do next, when to ask, and when to stop.

The controller evaluates candidate operations against:
- goal relevance and expected outcome progress;
- evidence sufficiency and ambiguity;
- whether a validated procedure already applies;
- expected discrimination/learning value;
- confidence and known failure modes;
- estimated CPU, memory, wall time and I/O;
- risk, permission and user-approval boundaries;
- opportunity cost and remaining session budget.

Initial controller is transparent and deterministic with a frozen baseline. Later learned policies may be proposed only as candidates and compared against that baseline under equal budgets. The controller can answer, retrieve, infer, decompose, ask, investigate, teach itself, test, revise, defer or stop. It cannot invent external permissions.

**Acceptance:** adversarial task sets verify that it asks on material ambiguity, refuses unauthorized side effects, avoids repeated futile work, respects deadlines/budgets and chooses useful operations over cheap but irrelevant ones.

### F6 — Learning mechanisms and developmental objectives
**Purpose:** specify what changes during training and what counts as progress.

Four linked targets:
1. declarative knowledge: facts, concepts, events and relations;
2. lexical/constructional knowledge: meanings and compositional language;
3. procedural competence: reusable ways to solve/act;
4. meta-procedural competence: choosing, composing, revising and stopping procedures.

Shared lifecycle:
`capture -> interpret -> compare -> propose -> test -> validate -> consolidate -> monitor -> revise`

Use complementary learning mechanisms where evidence supports them: incremental observation, contrastive learning, explanation/abduction, analogy, anti-unification, constraint discovery, procedure induction, concept boundary revision, active inquiry and failure diagnosis. No single fixed grammar should be mistaken for a universal learner. New mechanisms must compete on held-out transfer, cost and robustness.

Training objectives are behavioural and capability-based, not a single loss:
- predictive/explanatory consistency on withheld observations;
- successful application to unseen instances and surface forms;
- calibrated abstention and ambiguity handling;
- counterexample sensitivity and safe revision;
- retention without catastrophic interference;
- compositional transfer and representation reuse;
- lower cost for equal or better validated performance.

A training phase may optimize one objective, but the integrated score must expose trade-offs. Do not count memorization, imported tokens or training-set accuracy as intelligence.

### F7 — Evaluation, safety and change control
**Purpose:** stop the system from learning false shortcuts or silently damaging old capabilities.

Required test layers:
- unit/property tests for primitives and data contracts;
- leakage-resistant train/validation/test splits;
- adversarial, noisy, missing, contradictory and shifted examples;
- held-out composition and representation transfer;
- baseline comparisons and ablations;
- regression and retention after every consolidation;
- resource, determinism and restart tests;
- intent/meaning and interaction tests;
- safety/permission tests for any tool capability.

Candidate changes are staged, type-checked, resource-checked, replayed, counterexample-tested, held-out-tested and regression-tested before activation. Preserve previous versions and a rollback point. Every claimed capability has a benchmark, dataset manifest, run configuration, measured result and limitations.

### F8 — Runtime, deployment and observability
**Purpose:** make the same cognitive state executable on CPU-first hardware and recoverable on cheap/ephemeral compute.

Separate:
- cognitive engine: deterministic local compute;
- durable state: authoritative store and immutable episode/snapshot objects;
- runner: replaceable bounded worker;
- control plane: schedules and observes jobs, never becomes the brain;
- interface: text first; later voice/vision adapters;
- audit/evaluation: independent verification.

A run is a sequence of bounded, resumable shards with leases, idempotency, input-manifest hash, learner version, seed, budget, cursor, candidate IDs and commit version. GitHub Actions is suitable for tests and bounded experiments, not an indefinitely resident process. Cloudflare/Render can orchestrate or host lightweight ingress, not bypass their CPU/RAM/time limits. The eventual local runtime must be benchmarked on representative low-end CPU/RAM devices.

**Acceptance:** kill/restart at every commit boundary; resume without duplicated updates; same manifest yields deterministic replay; memory/CPU/wall-time ceilings are measured, not guessed.

## 4. What the December 31 launch can honestly include

A launchable first run needs:
- frozen source revision and dependency lock;
- reproducible tests and baseline reports;
- approved, versioned, small curriculum manifest;
- explicit source/licence/provenance status;
- deterministic train/validation/test partitioning;
- bounded CPU/RAM/time/candidate/record budgets;
- checkpoint and resume tested under forced interruption;
- immutable run journal and metrics;
- independent held-out evaluation;
- rollback path and a stop switch.

It may train the current bounded symbolic learners and test the shared lifecycle. It must not be described as general English acquisition, unrestricted reasoning, full multi-domain learning or completed AI.

## 5. Missing-subsystem ledger (current honest status)

| Subsystem | Current status | Before broad training? |
|---|---|---|
| Typed compute/inference primitives | G35 typed operation graph/executor; G36 registers G1/G2 inference under one shared budget. Still a narrow trusted operation set. | Broaden only with typed, tested primitives |
| Resource budgets | Per-operation and G27 cumulative step/candidate/record/wall-time budgets; DACS logical byte/resource limits. OS-enforced RAM/I/O and hardware profiling remain. | Yes before broad or unattended runs |
| Input/data ingestion | G25 metadata gate, G33 bounded hash-verified JSONL intake, and Android Hugging Face metadata discovery/cache across all 26 catalogue domains. No dataset payloads are downloaded by the all-domain discovery action; full decoding/normalization remains source-gated. | Yes before ingesting any corpus |
| Task/intent understanding | G34 typed intent frame plus a bounded controlled-language slice; G37 consumes resolved frames. No general natural-language parser or robust multi-turn discourse understanding. | Yes for open-domain interaction |
| Language/meaning | Controlled-language scaffolding only; no broad semantic grounding or open-domain generation. | Yes before language competence claims |
| Representation management | G41-G53 provide bounded contrastive, compositional, cross-domain, analogical, temporal and intervention-paired structural experiments. No unrestricted cross-view mapping or semantic grounding. | Yes before broad transfer claims |
| Cognitive workspace/controller | G35-G40 now connect typed execution, G36 inference, G37 intent-gated controller/episodes, G38 persistent workspace, G40 bounded plan selection; UnifiedCognitiveRuntime coordinates these with DACS. Plan candidates remain host-supplied. | Yes before autonomous interactive deployment |
| Memory | G37 episodic records, G38 append-only working memory and G39 evidence-gated procedure-pattern proposals. General semantic consolidation, all-support truth maintenance and dependency-safe retraction remain incomplete. | Yes for long-running autonomous learning |
| Learning | G24-G33 lifecycle and G41-G53 bounded learning/representation experiments exist; no general learner across arbitrary raw domains. | Narrow, reviewed curricula only |
| Evaluation | Historical G0-G53 regression passed 349 tests plus 3 subtests; the latest DACS/runtime/identity changes add acceptance tests awaiting a fresh full run. Broad natural-language/domain evaluation remains absent. | Yes: run current regression and define per-domain held-out tests |
| Safety/permissions | Provenance, validation, pure-only G37 execution and proposal-only specialists; general external-tool permission service remains absent. | Yes before external actions |
| Runtime/deployment | Android local runtime, persistent state, DACS residency and checkpoint workflows exist; full-device memory/energy benchmarks and production unattended scheduling remain. | Yes for production |
| Multimodal grounding | Not implemented | Yes only before claims/use of those modalities |

## 6. Implementation order — dependency-driven, not vanity gate counting

1. **Current integration baseline:** G34-G40, G35/G36 execution, G37 controller, G38 workspace, G39 consolidation, G40 planning and DACS are connected through UnifiedCognitiveRuntime; run the latest regression before extending.
2. **Dataset metadata and acquisition:** 26-domain Hugging Face metadata discovery/cache is implemented; keep payload acquisition separate and source/licence/review gated.
3. **Language and intent:** extend beyond the controlled-language slice only with ambiguity, negation, discourse and held-out natural-language tests.
4. **Resource enforcement:** add measured OS-level RAM/I/O/cancellation limits and device profiling; DACS logical byte caps alone are not sufficient.
5. **Memory revision:** extend G39 proposals into multi-support semantic consolidation, safe retraction, rollback and interference tests.
6. **Representation transfer:** extend G41-G53 only through evidence-backed held-out tasks; do not infer semantic or causal understanding from structural correlation.
7. **Curriculum expansion:** only after each domain has reliable intake, learner, independent tests and measurable transfer.
8. **Runtime and deployment:** bounded runner, checkpointing, observability, local CPU/RAM profiling, later modality adapters.

Workstreams can proceed in parallel, but integration and verification follow dependency order. Do not create new numbered milestones unless they introduce a measurable capability or close a blocking risk.

## 7. Research questions that remain open (do not hide them)

- What compact computational substrate gives the best generality/cost trade-off without pretrained weights?
- Which local update mechanisms can acquire abstractions without expensive global recomputation?
- How should the system invent, compare and replace representations when none of its current grammars fit?
- How can it infer intention and semantics from natural language without reducing meaning to keyword rules?
- How can it learn causal structure rather than correlations from passive text?
- How can memory consolidate without erasing provenance, counterexamples or rare-but-important knowledge?
- How should competing goals and uncertain evidence be prioritized under a finite budget?
- Which curricula produce transfer rather than benchmark-specific heuristics?
- How should competence be measured across retention, transfer, calibration, robustness, energy and latency?
- What mechanisms prevent self-modification from weakening validators or safety boundaries?

These are active research questions, not solved design details. The system must test competing mechanisms rather than declare a preferred theory correct in advance.


## 8. Current implementation evidence

As of 2026-12-31, the implemented sequence includes G34 typed intent frames, G35-G36 shared typed execution/inference, G37 intent-gated control and episodic journaling, G38 persistent working memory, G39 evidence-gated procedure consolidation, G40 bounded planning, and G41-G53 bounded concept/representation/event experiments. DACS v2 adds metadata-only selection, dependency-aware lazy loading, bounded cold/warm/hot residency, integrity-checked JSONL streaming and task-scoped release. UnifiedCognitiveRuntime connects DACS, G40, G37-G39 and optional proposal-only specialist workers under one budget. The last historical full G0-G53 run (run 52512839226) passed 349 tests and 3 subtests; new DACS/runtime/identity acceptance tests have since been added and require a fresh verification run. The Android Hugging Face action queries all 26 curriculum domains and caches only repository metadata; it does not download dataset files or model weights. These mechanisms do not establish broad natural-language understanding, autonomous plan invention, general intelligence or causal identification.


## G34 task-intent contract update

G34 now supplies a typed internal task-intent frame: candidate speech act, task family, desired outcome, constraints, context references, evidence spans, confidence basis, proposed permission scope and ambiguity notes. Its resolver abstains or requests clarification on weak or materially conflicting candidates. It deliberately grants no execution permission; action authorization remains a separate missing subsystem. G34 is not a natural-language parser and does not establish language understanding. GitHub Actions run [52321888033](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52321888033) passed **189 tests, 0 failures**, including all G34 tests, G19–G23 benchmarks and the bounded G27 session experiment.
