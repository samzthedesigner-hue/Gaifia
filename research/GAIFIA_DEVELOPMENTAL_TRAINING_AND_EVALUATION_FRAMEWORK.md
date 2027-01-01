# Gaifia Developmental Training and Evaluation Framework

**Status:** Architecture and phase-gate specification; implementation is incremental and must not be reported complete until executable gates pass.
**Architecture:** One autonomous controller, one shared provenance-aware cognitive state, demand-activated specialist workers; symbolic/developmental, CPU-first.
**Hard exclusions:** no Transformer, pretrained neural weights, external LLM as core intelligence, MoE, Mamba, neural expert routing, or GPU-cluster dependency.

## 1. Purpose

Provide Gaifia with a complete developmental lifecycle corresponding in purpose—not mechanism—to modern foundation-model training stages: broad foundational acquisition, guided competence shaping, preference/judgement learning, post-training, continual learning, and independent qualification.

The lifecycle trains and evaluates Gaifia's actual cognitive mechanisms. It does not train a hidden language model, and it must not turn dataset ingestion or memorization into a claim of intelligence.

## 2. Shared training contract

Every training example is an immutable, provenance-bearing experience. Every proposed cognitive change is a versioned candidate. No learner writes directly into active cognition.

Required transaction:

`source -> ingest -> normalize -> interpret -> represent -> candidate -> validate -> compare -> stage -> consolidate -> monitor -> rollback/revise`

Every stage records:
- run, stage, cohort, source and example identifiers;
- content and manifest digests, licence/permission and transformation lineage;
- learner/controller version, configuration, deterministic seed;
- train/validation/test split group and contamination checks;
- resource budget and actual CPU, peak RSS, bytes read/written, wall time, CCU vector;
- candidate changes, validator results, held-out outcomes and regression deltas;
- checkpoint digest, parent state version, commit/rollback decision.

A stage is resumable and idempotent. A changed manifest, source revision, learner version, configuration or split definition invalidates resume unless an explicit migration is supplied.

## 3. Developmental equivalents of the training lifecycle

### D0 — Foundational acquisition (pre-training equivalent)
**Goal:** build broad reusable foundations rather than next-token prediction.

Acquire and relate:
- lexical forms, senses, morphology and compositional constructions;
- entities, attributes, relations, events, temporal and spatial structures;
- mathematical objects, operations, constraints and proof/problem patterns;
- causal hypotheses, evidence, counterexamples and uncertainty;
- procedures, preconditions, effects, failure modes and recovery;
- domain concepts, taxonomies, analogies and cross-domain correspondences.

Learners may include incremental concept induction, relation discovery, explanation/abduction, constraint induction, analogy/anti-unification, procedure induction, and bounded prediction of structured consequences. No learner is accepted solely for reproducing training examples.

Curriculum progression: atomic examples -> contrastive examples -> compositional examples -> multi-step episodes -> cross-domain transfer. Balance domains and difficulty; preserve source-grouped held-out sets. Use active acquisition only where expected information gain justifies its measured cost.

**Gate:** held-out concept/relationship acquisition, compositional generalization, source attribution, contradiction handling, calibrated uncertainty, retention and resource envelope all meet declared thresholds. Failure blocks guided training.

### D1 — Guided competence development (SFT equivalent)
**Goal:** teach task execution and response competence using demonstrations, corrections, explanations and task/outcome pairs.

Target skills:
- parse task, intent, scope, constraints and success conditions;
- decompose and plan; select/reuse validated procedures;
- answer, explain, calculate, compare, summarize, transform and investigate;
- request clarification, cite evidence, disclose uncertainty and abstain;
- use tools only with permission and validate results.

A demonstration is represented as state/context, goal, constraints, candidate operation trace, result, evidence and evaluator rationale. Learn reusable methods and decision conditions, not verbatim response templates. Distinguish demonstration imitation from independent task success.

**Gate:** blind task completion, correct constraint following, multi-turn context, explanation fidelity, tool permission, transfer to unseen wording and regression against D0.

### D2 — Preference and judgement development (RLHF/DPO equivalent)
**Goal:** learn to rank and select outcomes that are more correct, useful, safe, grounded, calibrated and instruction-consistent.

Feedback sources:
- pairwise human preferences with explicit rubric and annotator disagreement;
- expert correctness judgements for domains requiring expertise;
- verified task outcomes and executable tests;
- evidence-grounding and provenance checks;
- safety and permission evaluations.

Do not treat popularity, style, confidence or length as correctness. Store preference context, rubric, annotator provenance, disagreement and confidence. Train a transparent preference model/ranker or structured decision policy over candidate outcomes. Compare against frozen baselines. Optimise under equal compute budgets and preserve a reject/abstain option.

**Gate:** preference consistency on held-out pairs, calibration, subgroup/domain error analysis, resistance to reward hacking, safety non-regression and measurable task utility. Human feedback cannot override hard safety or provenance constraints.

### D3 — Post-training and alignment
**Goal:** integrate capabilities into reliable behaviour.

Includes:
- instruction and dialogue consistency;
- uncertainty calibration and evidence-aware explanation;
- contradiction and correction handling;
- refusal, permission and tool-use boundaries;
- robust recovery after failed plans or invalid evidence;
- response quality and concise realisation;
- memory consolidation without catastrophic interference.

Changes are staged; no preference score can bypass factual, safety, permission or regression gates.

**Gate:** integrated scenario suites, adversarial prompts, long-context/multi-turn tests, refusal/over-refusal analysis, tool-boundary tests, factuality and evidence audits, retention and resource limits.

### D4 — Continual learning and developmental maintenance
**Goal:** keep learning after initial qualification without corrupting established competence.

Pipeline: capture -> diagnose novelty -> retrieve prior knowledge -> propose update -> test against counterexamples -> validate on replay and held-out probes -> consolidate transactionally -> monitor -> revise/retract if regressions emerge.

Use rehearsal/replay, dependency-aware invalidation, versioned belief states, contradiction sets, selective consolidation and rollback. Never silently erase contradictory evidence. New learning is quarantined until validated. Track forgetting, interference, stale knowledge and maintenance cost.

**Gate:** continual-learning streams show positive acquisition with bounded forgetting, no provenance loss, successful rollback, restart safety and bounded resource use.

### D5 — Qualification and release
**Goal:** establish what Gaifia can actually do.

A release requires independent evaluation across:
- foundational knowledge and compositional language;
- reasoning, maths, causal and procedural tasks;
- unfamiliar task transfer and cross-domain composition;
- instruction following and dialogue;
- evidence, calibration, abstention and contradiction handling;
- preference robustness and safety;
- retention, continual learning and recovery;
- CPU/RAM/storage/I/O/latency/energy proxy budgets;
- deterministic replay, restart, corruption and rollback.

Report per-domain scores, confidence intervals where sample size permits, failures, cost, and limitations. No aggregate score may hide a critical failure. Publish the exact benchmark manifest and run configuration.

## 4. Data governance and contamination prevention

Each corpus is independently approved for licence/terms, provenance, privacy, safety, quality and format. Keep raw source immutable; transformations are reproducible. Split by source/work/author/problem family and near-duplicate cluster before deriving examples. Keep test labels and answer keys inaccessible to training processes. A test set used for curriculum or tuning is retired and replaced. External datasets are never assumed freely usable merely because they are hosted publicly.

Use streaming and bounded shards; no full-corpus RAM loading. Dataset manifests pin hashes, source revisions, licences, split IDs, filtering policy and parser version.

## 5. Resource and checkpoint contract

All stages consume G54's multi-dimensional resource accounting. Preserve raw metrics; do not infer a universal CCU conversion until calibrated against measured workloads. Budgets include CPU time, wall time, peak RSS, persistent bytes, read/write bytes, operation/candidate counts and dependency/validation overhead.

Checkpoint transaction:
1. write candidate state and journal to temporary objects;
2. flush and digest;
3. validate schema, parent version, provenance closure and resource budget;
4. atomically publish checkpoint and cursor;
5. record commit receipt;
6. on restart, verify digests and replay idempotently.

A stage must pass forced termination at each commit boundary. GitHub Actions is for bounded shards/tests, not an always-on training host. The local CPU runtime is the eventual deployment reference; cloud runners are experiment infrastructure only.

## 6. Evaluation design

Maintain frozen baselines and distinct train, validation, development and sealed test sets. Use:
- unit/property/metamorphic tests for mechanisms;
- task-level outcome tests;
- adversarial and counterexample tests;
- compositional and cross-domain transfer;
- calibration and selective prediction;
- source attribution and evidence consistency;
- retention/interference and continual-learning streams;
- ablations to identify which learner caused gains;
- equal-budget comparisons;
- hardware/resource profiling.

Every benchmark has a version, purpose, skill map, split policy, scoring rubric, threshold, sample size rationale and known limitations. Human evaluation uses blinded, randomized comparisons and inter-rater analysis.

## 7. Promotion rules

A candidate is promoted only if:
- schema, provenance, licence and safety checks pass;
- the relevant stage gate passes on untouched held-out data;
- no critical regression or hard-bound violation occurs;
- performance is not explained by leakage or memorization;
- resource costs are measured and within budget;
- checkpoint/restart and rollback tests pass.

Otherwise quarantine, revise or reject. No automatic promotion based on training accuracy alone.

## 8. Implementation roadmap

The roadmap is intentionally staged. The specification is not proof that all stages exist.

- **G55:** training orchestration contracts, stage registry, immutable run manifests, gate model and status ledger.
- **G56:** dataset governance, provenance, licence, contamination and split tooling.
- **G57:** streaming curriculum ingestion and typed experience adapters.
- **G58:** foundational acquisition curriculum and multi-domain learner interfaces.
- **G59:** foundational evaluation harness, sealed sets and transfer tests.
- **G60:** guided competence / demonstration learning pipeline.
- **G61:** task and dialogue evaluation with held-out scenario generation.
- **G62:** preference data schema, rubric and blinded pairwise collection.
- **G63:** preference/judgement learner and reward-hacking tests.
- **G64:** post-training integration, safety and calibration gates.
- **G65:** continual learning, replay, anti-forgetting and rollback experiments.
- **G66:** resource profiling, G54 calibration integration and low-end CPU benchmarks.
- **G67:** end-to-end staged training run with interruption/recovery.
- **G68:** independent qualification, audit report and release decision.

Milestones may split further if a gate cannot be implemented and tested safely. No stage is marked complete from documentation alone.

## 9. Current truth

The existing first pilot is a narrow synthetic arithmetic lifecycle. It is useful as a pipeline smoke test, not as foundational acquisition, SFT, preference learning, RLHF, post-training or general competence. This framework defines the target; implementation and empirical validation remain outstanding.
