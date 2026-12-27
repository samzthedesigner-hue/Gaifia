# First Executable Learning Engine — Research and Experiment Specification

**Date:** 2026-12-27  
**Status:** Research specification committed for implementation planning; no Gaifia engine or learning run exists yet.  
**Purpose:** Convert the existing cognitive architecture into the smallest executable experiment that can demonstrate genuine incremental learning, useful transfer, correction, and resource savings on ordinary CPU hardware.

## 1. Why this is the next phase

The repository already contains broad architecture proposals for memory, reasoning, learning, procedural discovery, autonomous inquiry, DACS, datasets, and portable execution. The main gap is no executable cognitive kernel and no measured learning result.

The next step is therefore not another large subsystem or a provider deployment. It is a small, reproducible learning engine with a narrow task domain, a clear baseline, and an experiment that can falsify our assumptions.

**Primary research question:** Can Gaifia learn a reusable relational rule or procedure from examples, apply it to held-out cases, revise it when counterexamples arrive, and do so with less repeated computation than full recomputation—without sacrificing correctness?

## 2. Research foundations to adapt

### 2.1 Experience-based procedural learning

Soar's chunking mechanism summarizes subgoal problem solving into a reusable production. The official documentation describes both speed-up and transfer effects, and also discusses over-generality and correctness problems. Gaifia should borrow the testable idea—compress a successful trace into a reusable procedure—but not assume every successful trace is safe to generalize.

Source: https://soar.eecs.umich.edu/soar_manual/04_ProceduralKnowledgeLearning/

### 2.2 Learning programs from failures

Popper's inductive logic programming approach uses a generate → test → constrain loop. Failed hypotheses produce constraints that prune later search. It learns logic programs from positive examples, negative examples, and background knowledge. This is a strong candidate for Gaifia's bounded procedure-discovery research because it makes counterexamples operational rather than merely storing them.

Sources:
- https://link.springer.com/article/10.1007/s10994-020-05934-z
- https://github.com/logic-and-learning-lab/Popper

Gaifia should initially implement a smaller typed candidate language and a transparent bounded search, not take a dependency on Popper or SWI-Prolog before measuring the minimal kernel. A reference implementation can be used later as an experimental comparator if installation and runner costs are justified.

### 2.3 Incremental maintenance of derived knowledge

Semi-naive Datalog evaluation propagates only newly derived deltas rather than repeatedly joining all known facts. For deletions and rule changes, established materialization-maintenance research includes counting and Delete-and-Rederive (DRed) approaches. DRed conservatively over-deletes affected conclusions and then re-derives those still supported by alternative proofs.

Sources:
- https://www.cs.umd.edu/projects/hermes/publications/abstracts/mvi.html
- https://www.cs.ox.ac.uk/isg/tools/RDFox/2015/AAAI/Incremental/FullPaper/paper.pdf
- https://www.sciencedirect.com/science/article/pii/S0004370218307495

The first prototype should compare a simple dependency-directed invalidation/recompute method against a full rebuild. Do not implement a complex recursive deletion algorithm before correctness fixtures and profiling show it is needed.

### 2.4 Dataset discovery without bulk download

Hugging Face's Dataset Viewer API supports dataset validity checks, split discovery, previews, row retrieval, search, filtering, Parquet access and statistics. Hugging Face streaming iterates through selected records without first downloading an entire dataset. Parquet row-group streaming can further bound data transfer and memory.

Sources:
- https://huggingface.co/docs/dataset-viewer/quick_start
- https://huggingface.co/docs/datasets/main/stream
- https://huggingface.co/docs/hub/en/datasets-streaming

This is an acquisition mechanism, not a learning algorithm. Gaifia still has to normalize, interpret, test, generalize and apply the information.

## 3. First implementation boundary: structured cognition before open English

P0 should accept a small typed structured input format (JSON or a compact line-oriented DSL) rather than claim broad English understanding. The purpose is to isolate whether the reasoning and learning machinery works.

Initial supported forms:
- typed constants and variables;
- positive facts;
- finite positive Horn/Datalog-like rules;
- queries;
- positive and negative labelled examples for a target relation;
- provenance and source identifiers;
- explicit context/scope fields.

Example:

```text
parent(alice, ben).
parent(ben, cara).
grandparent(X, Z) :- parent(X, Y), parent(Y, Z).
```

A query for `grandparent(alice, cara)` should return a derivation containing the rule and both supporting facts.

Initial exclusions:
- arbitrary host-language code;
- unrestricted negation;
- unbounded function-term construction;
- open-domain English parsing;
- external tool execution;
- autonomous web browsing;
- neural weights or model inference APIs.

## 4. First learning experiment: relational rule acquisition

### 4.1 Task family

Start with finite relational domains that have a known generator and independently generated test cases:
- transitive relations (ancestor, reachability);
- role composition (grandparent from parent);
- list/sequence relations with bounded lengths;
- simple type/property implications;
- small arithmetic relations only after numeric semantics are specified.

Use synthetic generators first because we can control ground truth, create hard negatives and guarantee split separation. Public datasets come later, once the representation adapter and evaluation protocol are stable.

### 4.2 Learner loop

Implement a bounded, inspectable loop:

1. Receive background facts/rules and labelled positive/negative examples.
2. Generate candidate clauses from a restricted grammar.
3. Reject candidates that violate type, safety, variable-binding, recursion, or size constraints.
4. Execute candidates against training examples.
5. Reject candidates that miss positive examples or entail negative examples.
6. Convert each failure into a constraint that prunes equivalent or provably invalid candidate families.
7. Rank surviving candidates by simplicity and measured cost, not training accuracy alone.
8. Validate candidates on a separate validation split.
9. Test final candidates on a sealed held-out split.
10. Store the candidate, evidence, counterexamples, scope, cost and version.
11. Promote only after the acceptance gates pass.

Candidate search must be finite under explicit budgets: maximum clauses, literals per clause, predicate arity, variables, recursion depth, candidate count, inference steps, memory and wall time. If the search budget expires, return an incomplete result rather than silently accepting the best weak candidate.

### 4.3 Avoiding memorization

Split by underlying generated structures or rule templates, not by randomly splitting near-duplicate rows. The held-out set must contain new entities and combinations, and at least one evaluation should shift the size or shape of the input structures within the declared supported range.

Include:
- positive examples;
- explicit negative examples;
- near misses differing in one relation or role;
- irrelevant distractors;
- missing-premise cases;
- counterexamples introduced after initial promotion.

A candidate that only reproduces seen tuples is retrieval/memorization, not demonstrated rule learning.

## 5. Incremental learning versus full recomputation experiment

For each dataset size and update sequence, run two implementations against the same canonical facts and rules:

**Baseline A — full recomputation**
- Recompute the relevant deductive closure from the complete current input after each update.

**Candidate B — incremental**
- On insertions, propagate only newly added facts and newly enabled derivations through affected rules.
- Record premise/rule dependencies for each derived conclusion.
- On retraction, invalidate conclusions depending on the removed support, then recompute the affected region.
- Preserve conclusions with independent valid derivations.
- Compare the final state against a full recomputation oracle after every update.

Measure:
- identical derived fact sets;
- identical proof/support validity;
- inference operations and rule matches;
- CPU time;
- peak resident memory;
- number of touched facts/rules;
- update latency;
- storage overhead of dependency records;
- behaviour with multiple independent proofs;
- behaviour after rule changes.

Do not claim incremental efficiency merely because fewer functions were called. Report total work and memory overhead. If incremental maintenance is slower for small datasets, retain full recomputation as the simple fallback and identify the measured crossover.

## 6. Failure learning and controlled revision

When a candidate overgeneralizes, preserve the counterexample and use it to constrain later candidates. When it is too specific, identify which positive example it fails to cover and refine the candidate space. Do not automatically delete the old candidate or rewrite the background knowledge.

A promoted rule that later receives a counterexample must:
1. be marked disputed/suspended for the affected scope;
2. preserve the counterexample and original version;
3. identify conclusions depending on the rule;
4. invalidate or recompute affected conclusions;
5. generate specialization/splitting alternatives;
6. rerun positive, negative, near-miss, held-out and regression tests;
7. commit a new version only if it passes.

This is a controlled learning cycle, not unrestricted self-modification.

## 7. Dataset acquisition sequence

Do not start by ingesting every Hugging Face dataset. Build a source catalogue and adapters first.

**Stage A — metadata only**
- dataset ID and pinned revision;
- owner and source URL;
- description, configs, splits, features and sizes;
- licence/terms evidence;
- language/domain;
- known processing warnings;
- access status and last checked time.

**Stage B — bounded inspection**
- request a small preview or sample;
- estimate row size and schema;
- inspect label quality and duplicate patterns;
- test whether rows can map into Gaifia's typed representation;
- estimate bandwidth, CPU and memory cost.

**Stage C — controlled streaming**
- stream only selected splits/columns/records;
- checkpoint cursor and source revision;
- deduplicate by stable source-row identity where possible;
- preserve raw source pointer and normalized record provenance;
- stop on schema drift, licence uncertainty, malformed content or budget exhaustion.

**Stage D — learning evaluation**
- use source-level and template-level split hygiene;
- ensure no train/test leakage;
- measure transfer to independently generated or separately sourced tasks;
- record what the dataset can and cannot teach under the current representation.

A dataset may be discoverable but inaccessible, gated, non-commercial, unsuitable, or impossible to normalize safely. Public availability is not automatic permission to ingest or reuse.

## 8. Initial competence curriculum

The first curriculum should teach structures the current representation can express. It should not pretend to teach broad language or world knowledge before the required representation exists.

1. Term identity, types and variable binding.
2. Simple relation facts and queries.
3. One-rule deduction.
4. Multi-premise composition.
5. Repeated-variable constraints.
6. Positive and negative classification examples.
7. Generalization across new entity identifiers.
8. Near-miss discrimination.
9. Multi-step relational paths.
10. Counterexample-driven specialization.
11. Rule revision and dependency invalidation.
12. Procedure reuse on a new task family.
13. Resource-aware stopping and explicit unknown/incomplete results.

Each lesson has training, validation and sealed transfer examples.

## 9. Architecture interfaces for the first implementation

Suggested minimal contracts:

- `FactStore`: insert, retract, query, enumerate by predicate/type.
- `RuleStore`: add, version, suspend and retrieve bounded rules.
- `Unifier`: typed term matching and substitution.
- `InferenceEngine`: query, bounded closure, proof trace.
- `DependencyIndex`: premise-to-conclusion and rule-to-conclusion links.
- `EpisodeRecorder`: record input, actions, result, feedback, provenance and cost.
- `CandidateGenerator`: enumerate bounded clauses/procedures.
- `CandidateEvaluator`: run positive, negative and near-miss tests.
- `FailureConstraintStore`: retain counterexample-derived search constraints.
- `PromotionManager`: stage, validate, commit, suspend and rollback.
- `BudgetGuard`: enforce steps, candidates, depth, memory and deadline.
- `BenchmarkRunner`: run baselines and emit machine-readable metrics.

Keep these as modules in one process initially. No separate subagent services are required to validate the first learning engine.

## 10. First experiment matrix

| Experiment | Baseline | Candidate | Required result |
|---|---|---|---|
| E1 sound inference | Hand-calculated fixtures | P0 rule engine | Exact expected closure and proofs |
| E2 incremental insertion | Full rebuild | Delta propagation | Identical closure; compare total work |
| E3 incremental retraction | Full rebuild | Dependency invalidation + affected recompute | Identical closure after every update |
| E4 rule induction | Memorization baseline | Bounded generate-test-constrain learner | Held-out relational transfer |
| E5 counterexample revision | Frozen initial rule | Failure-constrained revised rule | Correctly reject near-miss and recover valid cases |
| E6 procedure reuse | Primitive reasoning only | Learned procedure | Same correctness with reduced cost or broader transfer |
| E7 interruption | Single uninterrupted run | Checkpoint/resume | Identical final state, no duplicate commits |
| E8 resource scaling | Fixed workload sizes | Increasing facts/rules/examples | Report time, memory and crossover honestly |

Every result records code commit, dataset/fixture revision, seed, runtime, CPU, memory, budget, outcome and artifact hash.

## 11. Acceptance gates

**Gate G0 — trusted substrate**
- typed terms and stable IDs;
- deterministic serialization;
- explicit resource budget;
- provenance records;
- test harness and machine-readable report.

**Gate G1 — sound reasoning**
- unification and positive rule evaluation;
- proof traces;
- no unsupported conclusion in the fixed suite;
- bounded termination and explicit budget exhaustion.

**Gate G2 — correct incremental updates**
- insertions and retractions match full recomputation;
- alternative derivations remain supported;
- dependency invalidation is complete;
- update cost and memory overhead measured.

**Gate G3 — demonstrated learning**
- learner induces a rule from examples rather than being handed the target rule;
- sealed held-out examples pass;
- near misses and negative examples are rejected;
- counterexample revision works;
- learned procedure provides measurable transfer or cost benefit.

**Gate G4 — resumable training**
- interrupted batches resume deterministically;
- duplicate execution does not duplicate durable effects;
- checkpoints are verified before atomic promotion.

No gate can be passed by documentation alone.

## 12. Tool-use and agent-skill training: later, but designed for the same learner

Tool use should be represented as a typed action schema, not a natural-language string that can execute itself. A tool declaration includes name, purpose, input schema, output schema, preconditions, permissions, side-effect class, timeout, cost and failure modes.

Training progression:
1. Learn tool schemas from reviewed declarations.
2. Match a structured goal to a candidate tool.
3. Fill typed arguments.
4. Predict expected output shape.
5. Execute only against mock tools.
6. Compare actual output with expected postconditions.
7. Learn recovery from timeout, invalid arguments and partial failure.
8. Transfer to unseen tools with compatible schemas.
9. Require explicit authorization for external side effects.

The first tool-learning tests should use deterministic local mock tools. Live web, filesystem, account, payment, messaging or deployment actions remain disabled until the permission and audit system exists.

## 13. Identity, personality and safeguards: separate learning targets

Gaifia's identity should be a versioned self-description containing origin, architecture, capabilities, limitations, development history and verified facts. It must not invent experiences or claim unimplemented capabilities.

Communication style is a configurable behavioural policy learned from approved examples and user feedback. Style adaptation cannot override truthfulness, uncertainty reporting, safety rules or permission boundaries.

Safeguards have two layers:
- **Learned recognition:** examples and counterexamples teach the system to identify risky requests, prompt injection, privacy violations, untrusted data and uncertain situations.
- **Protected enforcement:** the kernel enforces tool permissions, data access, execution limits, confirmation requirements, provenance preservation, audit and rollback. Learned policies cannot disable these controls.

These capabilities use the same learning lifecycle but are not part of G0–G3. Do not delay the first executable learner by trying to train personality, broad language and all safety categories simultaneously.

## 14. Risks and unresolved questions

- Candidate-space bias may prevent the learner from discovering the intended rule.
- A narrow DSL can make search tractable but cap expressivity.
- A broader DSL can explode search cost.
- Synthetic benchmarks may reward exploiting generator quirks; use independent generators and later external tasks.
- Incremental deletion is harder than insertion, especially with recursion and alternative proofs.
- Provenance/dependency tracking costs memory.
- Structured learning success does not establish natural-language understanding.
- Public datasets may have unclear licences, noisy labels, leakage or incompatible schemas.
- A learned tool-selection policy may exploit mock-environment shortcuts; test on unseen schemas and failure conditions.
- The right balance between online updates and deferred consolidation remains empirical.

## 15. Current status

- Research foundations reviewed: Soar chunking, Popper-style failure-directed ILP, semi-naive Datalog evaluation, incremental view maintenance, Hugging Face Dataset Viewer and streaming.
- Architecture and experiment plan written.
- No Gaifia source code has been implemented.
- No dataset has been ingested.
- No learning or inference benchmark has been run.
- No training result is claimed.

**Recommended immediate implementation:** G0 and the smallest G1 structured reasoning kernel. Then run E1 before implementing E2–E5. The first goal is a trustworthy executable learning substrate, not a feature-rich autonomous agent.
