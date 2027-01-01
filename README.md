# Gaifia — Lightweight Developmental AI Research

**Status:** Executable bounded cognitive prototypes through G60. The G0–G60 regression suite and configured benchmarks passed on 2027-01-01 (536 tests); the Android arm64 debug APK build, lazy-page lifecycle tests, APK verification and artifact upload also passed. G55–G60 provide a verified but deliberately narrow developmental-training pipeline: curated, provenance-bound structured relational acquisition and reviewer-corrected guided demonstrations, not broad natural-language learning or general-purpose intelligence. This remains a research system, not yet a general-purpose AI assistant.  
**Research baseline:** 2026-12-26  
**Current build date:** 2027-01-01  
**Initial interface target:** Text  
**Core constraints:** CPU-first; no pretrained model weights, Transformer/BERT/attention network, Mamba, neural MoE, or external LLM required for core cognition.

Gaifia investigates whether a compact, non-neural computational architecture can progressively acquire language, concepts, knowledge, reasoning procedures, and new problem-solving capabilities on ordinary consumer hardware.

Teaching and file ingestion are acquisition channels, not intelligence by themselves. Acquired information must be interpreted, structured, connected, tested, and used in new situations. Sources include curated public datasets discoverable through Hugging Face metadata, human teaching and Gaifia's own experience. AI-assisted training is deliberately deferred and is not part of this implementation pass.

## Core research hypothesis

Capabilities may develop through the interaction of:
- compact general computational operations;
- explicit, revisable representations of meaning and knowledge;
- experience-driven procedural learning;
- bounded reasoning and metareasoning;
- integrated memory consolidation, correction, and controlled forgetting;
- construction and validation of new procedures.

This remains a research hypothesis. The current prototypes establish narrow structured reasoning, relational rule induction, typed operation control, and bounded structured feature discrimination; they do not establish general concept understanding or natural-language acquisition.

## Non-goals

- No pretrained model or external LLM API as core intelligence.
- No API wrapper presented as independently developed AI.
- No TF-IDF, fuzzy matching, vector search, or RAG as the intelligence mechanism. Retrieval may support memory.
- No equating stored facts/documents with understanding.
- No human-level or frontier-model claims without reproducible evidence.
- No separate coding brain; programming is intended as a competence of the same shared cognitive architecture.

## First bounded training launch

The first reproducible training pilot is prepared in [research/FIRST_TRAINING_PILOT.md](research/FIRST_TRAINING_PILOT.md). It uses a provenance- and license-declared synthetic arithmetic curriculum, the existing G24 learner and G27 restart-safe session runner, a frozen manifest/code revision lock, bounded CPU budgets, persistent cognitive state, append-only metrics, and GitHub Actions checkpoint artifacts. Run it manually with explicit confirmation; start with one episode and resume with the same revision. This validates a narrow training pipeline only, not general intelligence or natural-language learning.

## Android on-device training application

The `phone-full-training` branch adds a native Android application for local training on an arm64 phone. It embeds the existing Gaifia Python cognitive engines; the training service runs on the device and persists cognitive state/checkpoints in app-private storage. GitHub Actions only builds the APK and does not train Gaifia. See [research/ANDROID_ON_DEVICE_TRAINING.md](research/ANDROID_ON_DEVICE_TRAINING.md).



**Build and release:** all GitHub workflows are manual-only. The Android release workflow is `.github/workflows/android-release.yml`; it runs the full Python regression and Android lifecycle tests, builds and verifies the arm64 installable APK, and publishes the APK with a SHA-256 checksum. See [the Android release procedure](research/ANDROID_RELEASE_PROCEDURE.md). No workflow is started by pushing commits. The current release APK is debug-signed; stable production upgrades need a private persistent signing keystore.

The Android cognitive task panel also exposes a bounded G42/G43 analogy-transfer operation: it aligns two typed relational rules and validates a projected target rule against caller-designated held-out cases. This is evidence for those supplied cases only; transfer reports are task-scoped, are not independently attested, and are never auto-promoted to durable procedures.

The phone curriculum runs 16 synthetic held-out episodes across arithmetic, n-ary mathematics and typed relational patterns labelled for programming, physics, biology, history, geography, economics, law, environmental science and social science. The same relational learner is reused across these domains; these are structural exercises, not complete domain understanding. The app also supports Hugging Face metadata inspection and metadata-only discovery across all 26 catalogue domains, with a seven-day on-device metadata cache; the all-domain discovery action does not download dataset files or model weights. Existing separately gated acquisition features remain explicit opt-in paths. DACS streaming, structured arithmetic/n-ary/relational dataset training, safe Python AST observations, controlled-language teaching, checkpointed consolidation, G0-G6 gate evidence and full local regression remain available. Bounded native typed plan synthesis, evidence-driven clarification questions, revision-pinned provider streaming into arithmetic/relational, controlled-language and static Python-structure validators, atomic memory revision and dependency-aware recomputation, selective forgetting, and portable cognitive checkpoint import, selective memory retraction, consent-based knowledge persistence/relearning, deterministic evidence-bound response realization, explicit causal-path explanation and bounded structural counterfactuals from evidence-linked models, and the Android unified-runtime task panel are now integrated. Broad compositional language, general-English comprehension, programming semantics, causal science, general procedure invention and fully autonomous integration remain incomplete until their full adapters and held-out acceptance criteria pass.

## Research documents
- [G13 cost-bounded active inquiry](research/G13_ACTIVE_INQUIRY.md)
- [G18 robust inquiry with missing evidence and held-out audit](research/G18_ROBUST_ACTIVE_INQUIRY.md)
- [G19 paired multi-world active-inquiry comparison](research/G19_MULTIWORLD_ACTIVE_INQUIRY.md)
- [G20 inquiry under unreliable and shifted evidence](research/G20_UNRELIABLE_EVIDENCE_INQUIRY.md)
- [G21 anchor-calibrated source reliability](research/G21_ANCHOR_CALIBRATED_SOURCE_RELIABILITY.md)
- [G22 source drift and correlated errors](research/G22_SOURCE_DRIFT_AND_CORRELATED_ERRORS.md)
- [G23 deceptive sources and group-aware evidence](research/G23_DECEPTIVE_SOURCES_AND_GROUP_AWARE_EVIDENCE.md)
- [G24 first unified developmental learning cycle](research/G24_FIRST_UNIFIED_LEARNING_CYCLE.md)
- [G26 multi-episode learning cohort](research/G26_MULTI_EPISODE_LEARNING_COHORT.md)
- [G27 restart-safe bounded training sessions](research/G27_RESTART_SAFE_TRAINING_SESSIONS.md)
- [G28 n-ary compositional induction](research/G28_NARY_COMPOSITIONAL_INDUCTION.md)
- [G29 n-ary learning lifecycle](research/G29_NARY_LEARNING_LIFECYCLE.md)
- [G30 multi-domain resumable training](research/G30_MULTI_DOMAIN_RESUMABLE_TRAINING.md)
- [G31 relational multi-domain learning](research/G31_RELATIONAL_MULTI_DOMAIN_LEARNING.md)
- [G32 branching relational learning](research/G32_BRANCHING_RELATIONAL_LEARNING.md)
- [G33 bounded curriculum stream intake](research/G33_BOUNDED_CURRICULUM_STREAM_INTAKE.md)
- [G34 typed task-intent frame](research/G34_TYPED_TASK_INTENT_FRAME.md)
- [G35 unified cognitive operation runtime](research/G35_UNIFIED_COGNITIVE_OPERATION_RUNTIME.md)
- [G36 core inference runtime integration](research/G36_CORE_INFERENCE_RUNTIME_INTEGRATION.md)
- [G37 cognitive control and episodic memory](research/G37_COGNITIVE_CONTROL_AND_EPISODIC_MEMORY.md)
- [G38 persistent cognitive workspace](research/G38_PERSISTENT_COGNITIVE_WORKSPACE.md)
- [G39 evidence-gated memory consolidation](research/G39_EVIDENCE_GATED_MEMORY_CONSOLIDATION.md)
- [G40 deterministic adaptive planning](research/G40_ADAPTIVE_PLANNING.md)
- [G41 contrastive concept-dimension discovery](research/G41_CONTRASTIVE_CONCEPT_DIMENSION_DISCOVERY.md)
- [G42 cross-domain relational concept alignment](research/G42_CROSS_DOMAIN_RELATIONAL_CONCEPT_ALIGNMENT.md)
- [G43 evidence-tested analogical transfer](research/G43_EVIDENCE_TESTED_ANALOGICAL_TRANSFER.md)
- [G44 compositional concept construction](research/G44_COMPOSITIONAL_CONCEPT_CONSTRUCTION.md)
- [G45 autonomous representation construction](research/G45_AUTONOMOUS_REPRESENTATION_CONSTRUCTION.md)

- [G46 sealed representation evaluation](research/G46_SEALED_REPRESENTATION_EVALUATION.md)
- [G47 experience-to-representation construction](research/G47_EXPERIENCE_TO_REPRESENTATION_CONSTRUCTION.md)
- [G48 label-blind temporal motif induction](research/G48_LABEL_BLIND_TEMPORAL_MOTIF_INDUCTION.md)
- [G49 symbol-invariant temporal role-pattern induction](research/G49_SYMBOL_INVARIANT_TEMPORAL_ROLE_PATTERNS.md)
- [G50 compositional event-structure discovery](research/G50_COMPOSITIONAL_EVENT_STRUCTURE_DISCOVERY.md)
- [G51 non-local event-dependency discovery](research/G51_NONLOCAL_EVENT_DEPENDENCY_DISCOVERY.md)
- [G52 competing explanations and evidence-based rejection](research/G52_COMPETING_EXPLANATIONS_AND_REJECTION.md)
- [G53 intervention-paired counterfactual sensitivity](research/G53_INTERVENTION_PAIRED_COUNTERFACTUAL_SENSITIVITY.md)
- [G54 cognitive capacity calibration and measurement](research/G54_COGNITIVE_CAPACITY_CALIBRATION.md)
- [Demand-Activated Cognitive Subsystems and lazy loading](research/DEMAND_ACTIVATED_COGNITIVE_SUBSYSTEMS.md)
- [Pre-training foundations and runtime contract](research/PRETRAINING_FOUNDATIONS_AND_RUNTIME_CONTRACT.md)

- [Architecture research map](research/ARCHITECTURE_RESEARCH_MAP.md)
- [Research summary](research/RESEARCH_SUMMARY.md)
- [Architecture proposal](research/ARCHITECTURE_PROPOSAL.md)
- [P0 technical design](research/P0_TECHNICAL_DESIGN.md)
- [Deep research phase 1](research/DEEP_RESEARCH_PHASE_1.md)
- [Unified learning mechanism](research/UNIFIED_LEARNING_MECHANISM.md)
- [Memory and concept development](research/MEMORY_AND_CONCEPT_DEVELOPMENT.md)
- [Discovery and adaptive computation](research/DISCOVERY_AND_ADAPTIVE_COMPUTATION.md)
- [Operator discovery and safe self-improvement](research/OPERATOR_DISCOVERY_AND_SAFE_SELF_IMPROVEMENT.md)
- [Representation discovery and controlled change](research/REPRESENTATION_DISCOVERY_AND_CONTROLLED_CHANGE.md)
- [Autonomous question discovery and evidence-seeking](research/AUTONOMOUS_QUESTION_DISCOVERY.md)
- [Integrated cognitive architecture](research/INTEGRATED_COGNITIVE_ARCHITECTURE.md)
- [Demand-activated cognitive subsystems](research/DEMAND_ACTIVATED_COGNITIVE_SUBSYSTEMS.md)
- [Resource-bounded training and portable execution](research/RESOURCE_BOUNDED_TRAINING_AND_PORTABLE_EXECUTION.md)
- [External learning sources and AI-assisted development](research/EXTERNAL_LEARNING_SOURCES_AND_AI_ASSISTED_DEVELOPMENT.md)
- [Evaluation and test plan](research/EVALUATION_AND_TEST_PLAN.md)
- [Decision log](research/DECISIONS.md)
- [First executable learning engine specification](research/FIRST_EXECUTABLE_LEARNING_ENGINE.md)
- [G0/G1 implementation report](research/G0_G1_IMPLEMENTATION_REPORT.md)
- [G2 incremental inference](research/G2_INCREMENTAL_INFERENCE.md)
- [G3 bounded rule induction](research/G3_BOUNDED_RULE_INDUCTION.md)
- [G4 multi-episode revision](research/G4_MULTI_EPISODE_REVISION.md)
- [G5 generated generalization](research/G5_GENERATED_GENERALIZATION.md)
- [G6 variable-length chain induction](research/G6_VARIABLE_LENGTH_CHAIN_INDUCTION.md)
- [G7 branching relational induction](research/G7_BRANCHING_RELATIONAL_INDUCTION.md)
- [G8 evidence-driven representation selection](research/G8_REPRESENTATION_SELECTION.md)
- [G9 reusable intermediate relation invention](research/G9_REUSABLE_INTERMEDIATE_RELATION_INVENTION.md)
- [G10 abstraction efficiency](research/G10_ABSTRACTION_EFFICIENCY.md)
- [G11 observation-first motif discovery](research/G11_OBSERVATION_FIRST_MOTIF_DISCOVERY.md)
- [G12 contrastive abstraction evaluation](research/G12_CONTRASTIVE_ABSTRACTION_EVALUATION.md)
- [G14 non-relational arithmetic procedure learning](research/G14_NONRELATIONAL_PROCEDURE_LEARNING.md)
- [G15 persistent cognitive state](research/G15_PERSISTENT_COGNITIVE_STATE.md)
- [G16 persistent procedural memory](research/G16_PERSISTENT_PROCEDURAL_MEMORY.md)
- [G17 shared procedure lifecycle (implemented; 97-test CI pass) — proposed protocol](research/G17_SHARED_PROCEDURE_LIFECYCLE.md)

## Implemented gates

| Gate | Implementation | Verified status |
|---|---|---|
| G0 | Typed terms/atoms, provenance-bearing records, dependency checks, deterministic serialization/digests, explicit budgets, in-memory store | Included in passing CI |
| G1 | Typed unification, safe positive function-free Horn rules, bounded forward chaining, proof traces | Included in passing CI |
| G2 | Semi-naive delta evaluation compared against naive reference evaluator | Included in passing CI |
| G3 | Bounded two-link binary relational rule induction from positive/negative examples | Included in passing CI |
| G4 | In-memory multi-episode evidence accumulation and counterexample-driven candidate invalidation | Included in passing CI |
| G5 | Generated disjoint-split transfer across three relation/type families | 12/12 synthetic trials passed; included in passing CI |
| G6 | Configurable typed binary relation-chain induction; three-link discovery and held-out transfer | 2 task families passed; four G6 tests included in passing CI |
| G7 | Bounded connected relational body-graph induction, including branching and cycles | Two task families transferred; four G7 tests passed in full CI |
| G8 | Evidence-driven selection between chain and connected-graph representation families | Four G8 tests passed; 50-test G0–G8 regression passed |
| G9 | Invent and reuse an intermediate relation by factoring common structure across learned procedures | Five G9 tests passed; 55-test G0–G9 regression passed |
| G10 | Compare unfactored and factored inference by exact projected closure and deterministic join-attempt counts | Four G10 tests passed in the 59-test G0–G10 regression |
| G11 | Discover recurring typed two-edge relational motifs directly from observations | Four G11 tests passed in the 63-test G0–G12 regression |
| G12 | Contrastive scoring of motif proposals against supplied positive/negative labels; counterexample-based eligibility revision | Five G12 tests; included in passing full regression |
| G13 | Cost-bounded active inquiry by hypothesis disagreement, compared with seeded random selection | Six G13 tests; included in passing G0–G15 regression |
| G14 | Bounded arithmetic-expression induction, ambiguity detection, counterexample revision, and held-out transfer across four function families | Seven G14 tests; included in passing G0–G15 regression |

| G15 | Atomic file-backed cognitive snapshots, integrity checks, restart recovery, dependency restoration and explicit rollback | Six G15 tests; included in passing G0–G15 regression |
| G16 | Validated arithmetic procedures promoted into persistent memory and safely executed after restart | Six G16 tests; passed in 93-test G0–G16 regression |
| G17 | Shared persistent promotion/execution lifecycle for arithmetic and relational procedures | 97-test full regression passed |
| G18 | Missing-aware inquiry with independent post-inquiry audit; failed audit blocks selection | 102-test full regression passed |
| G19 | Paired seeded multi-world disagreement-vs-random inquiry benchmark with disjoint audit sets | 106-test full regression passed; 30-world benchmark recorded below |
| G20 | Inquiry under noise, missingness, contradictions, distribution shift and misspecified candidate sets | 113-test full regression and paired adverse-evidence benchmark passed |
| G21 | Anchor-calibrated source reliability, weighted aggregation and calibration diagnostics | 118-test full regression and three-condition benchmark passed |
| G22 | Time-window reliability drift and pairwise shared-error diagnostics | 123-test full regression and G19–G23 benchmarks passed |
| G23 | Post-calibration deception, sparse anchors, anchor-detected groups, abstention and known-group oracle comparison | 129-test G0–G23 regression passed in run 117 |
| G24 | End-to-end arithmetic experience acquisition, bounded induction, disjoint held-out validation, persistent promotion and restart replay | 133-test G0–G24 regression passed in run 120 |
| G25 | Metadata-first curriculum intake, conservative provenance/licence gates, duplicate corpus rejection and deterministic group-disjoint experience split | 11 G25 tests included in passing 144-test G0–G25 regression |
| G26 | Multi-episode cohort runner: three separate arithmetic tasks, disjoint held-out transfer, shared persistent store, restart recovery and failure isolation | 4 G26 tests included in passing 148-test G0–G26 regression (run 125) |
| G27 | Restart-safe bounded session runner with manifest integrity, atomic cursor journal, pause/resume, crash recovery after acquisition, and idempotent completion | 6 G27 tests included in passing 154-test G0–G27 regression (run 131); bounded two-episode CI session passed |
| G28 | N-ary compositional integer-function induction over indexed variables, with arithmetic and min/max primitives, canonicalization, held-out transfer tests and bounded search | 5 G28 tests included in passing 159-test G0–G28 regression (run 140) |
| G29 | G28 n-ary expressions connected to shared procedure lifecycle: experience acquisition, disjoint held-out validation, durable promotion and post-restart replay | 5 G29 tests included in passing 164-test G0–G29 regression (run 145) |
| G30 | One G27 session schedules two-input arithmetic and n-ary expression learners with shared pause/resume journal and domain-bound manifest | 3 G30 tests included in passing 167-test G0–G30 regression (run 149); multi-domain resume and interruption recovery passed |
| G31 | Relational chain learner added to the same persistent lifecycle and resumable session; entity-disjoint held-out validation and post-restart replay | 4 G31 tests included in passing 171-test G0–G31 regression (run 159); three-adapter session and crash recovery passed |
| G32 | Branching relational graph induction connected to durable procedure promotion, held-out validation and resumable sessions | Included in the 216-test full regression; branching-graph session path exercised |
| G33 | Bounded hash-verified JSONL curriculum stream intake with byte/record caps, strict schema, duplicate rejection and provenance locator retention | Included in the 216-test full regression; does not discover sources or semantically parse content |
| G34 | Typed task-intent candidate frame with evidence spans, confidence basis, ambiguity handling, abstention and strict separation from execution permission | Included in the 216-test full regression; not a natural-language parser |
| G35 | Typed deterministic operation runtime with lineage, explicit effects, pure-by-default execution, shared budgets and replay-stable traces | Included in passing 216-test regression |
| G36 | G1 forward chaining and G2 semi-naive inference registered as operations; paired closure parity and shared-budget tests | Included in passing 216-test regression |
| G37 | Deterministic intent-gated controller connects G34, G35/G36 and persistent episodic memory; safe abstention, action blocking, episode journaling, idempotent replay, actual logical resource accounting and partial-result deferral | Included in passing 265-test G0–G41 regression |
| G38 | Append-only persistent working-memory workspace with goals, dependencies, assumptions, intermediate results, open questions, revision checks and closure validation | Included in passing 265-test G0–G41 regression |
| G39 | Evidence-gated procedure-pattern proposals from repeated successful episodes; canonicalizes graph order and node IDs, validates trace/graph consistency, separates task families and operation versions, and compares output types for conflicts | 13 G39 tests including real G37 controller-episode integration; included in passing 265-test regression |
| G40 | Bounded deterministic selection and failure-triggered revision among caller-supplied typed G35 plans; persistent strategy observations remain audit-only | 10 G40 tests; included in passing 265-test G0–G41 regression |
| G41 | Discovers explicit categorical/boolean feature conditions and numeric thresholds from structured contrastive examples; requires disjoint held-out verification and exposes rejected hypotheses | 10 G41 tests; included in passing 265-test regression |

**Latest verified full regression:** GitHub Actions run [52332866383](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52332866383) passed **253 pytest tests plus 3 subtests, 0 failures**, all G19–G23 benchmarks, and the bounded G27 resumable-session experiment at code commit `3553d05d3178624fb5831076f64a08ed4ac6eb46`. Pytest discovery is now used so both pytest-style and unittest-style tests execute; this exposed and fixed a G39 output-type grouping defect that the previous unittest-only workflow had missed. G35 remains the canonical operation runtime; G37 connects it to intent gating and persistent episodic memory.

## G18 experiment boundary

G18 extends G13 with explicit missing answers and a separate post-inquiry adequacy audit. Missing answers are not treated as negative evidence. A unique survivor is only a candidate; selection requires passing a non-empty independent audit. The current gate does not yet sweep generated noise rates, repeated contradictions, or multiple shifted worlds. See the G18 report.

## G22 source drift boundary

G22 compared 600 early and 600 recent anchors per source. The deliberately degrading source fell from 0.935 to 0.518 smoothed accuracy and was flagged; the stable source changed by only −0.010 and was not flagged. The two shared-shock sources had a 1.00 shared-error overlap score and were linked. This is a diagnostic only; it does not yet correct correlated groups or prove reliability under deceptive anchor behaviour.

## G20 adverse-evidence inquiry boundary

G20 tested controlled response noise, missing answers, contradictory labels from repeated observations, shifted audit labels and candidate-set misspecification. Disagreement was more query-efficient, but less reliable than random in noisy conditions. Both strategies abstained in all deliberately misspecified worlds. G21 adds anchor-calibrated source reliability, weighted evidence aggregation and calibration diagnostics. Under independent and adversarial-source conditions it improved accuracy and Brier score; correlated errors remained a weakness. G22 begins testing temporal drift and shared error patterns. G23 tests a harder boundary: sources that pass calibration and change behaviour afterward.

## G19 multi-world inquiry boundary

G19 generates independently seeded finite worlds and compares disagreement-guided selection with seeded random selection under identical query budgets. Each world separates the training-query pool from a held-out audit partition. The selector cannot query audit items; audit labels are checked only after inquiry stops. Across 30 paired seeded worlds, disagreement averaged 2.40 queries versus 3.53 for random, with both achieving exact finite-audit agreement in all worlds. Noise, missingness sweeps, repeated contradictory answers and candidate-set misspecification remain future work. See the G19 report for exact measured results and limitations.

## G23 deceptive-source boundary

G23 compares majority, anchor-weighted, abstaining, anchor-detected-group and known-group-oracle aggregation. The oracle uses hidden group membership and is an upper bound, not a deployable detector. If sources are honest on every calibration anchor and coordinate deception only afterward, anchor-only evidence cannot identify that future change. See the G23 report.

## G26 multi-episode cohort boundary

G26 ran three separately specified tasks (addition, subtraction and multiplication) through the existing bounded G24 arithmetic cycle, sharing one persistent store while retaining distinct procedure identities and disjoint held-out input pairs. All three procedures survived store reopening. An intentionally contradictory episode was isolated without blocking a later valid episode; a zero-step budget was reported as deferred, not learned. This is repeated execution of a fixed arithmetic grammar, not shared concept discovery, programming competence or cross-domain transfer. Four G26 tests were included in the 148-test run 125. See [G26 report](research/G26_MULTI_EPISODE_LEARNING_COHORT.md).

## G25 curriculum intake boundary

G25 adds a metadata-first eligibility gate and deterministic group-disjoint experience split across broad curriculum domains. It rejects unknown licences, known benchmark contamination, personal data, executable payloads, duplicate corpus fingerprints, malformed provenance and low-quality metadata; missing safety review is quarantined. This does not download datasets or create learned competence. The intake API is separate from G24's narrow arithmetic learning cycle. Run 123 passed all 144 tests, including 11 G25 tests; G19–G23 benchmark steps also completed. See [G25 report](research/G25_METADATA_FIRST_CURRICULUM.md).

## Training status

Gaifia currently runs algorithmic learning experiments (induction, generalization, abstraction and revision), not neural-weight training. These tests evaluate whether experience changes reusable competence within bounded grammars. The architecture research map defines the next training-readiness gates. G24 connects example acquisition, bounded candidate induction, disjoint validation, persistent promotion and post-restart replay into one narrow executable cycle. G26 repeats this narrow cycle across several arithmetic episodes in one persistent store. G27 adds a restart-safe session journal; G30/G31 schedule two-input arithmetic, n-ary integer expressions and typed relational chains through that journal. The relational task transfers a learned two-link rule to disjoint held-out entities. This is resumable multi-grammar symbolic training, not broad-domain learning or neural-weight training. G18 is an inquiry-safety prototype, not a full robust active-learning evaluation.

## G12 experiment boundary

G12 scores G11's observation-first motif proposals against explicit positive and negative endpoint-pair labels. It reports precision, recall and F1, rejects frequent distractors, and lets later counterexamples change candidate eligibility. Candidate proposals remain unpromoted; labels are externally supplied and the motif grammar remains two-edge paths. See the G12 report.

## G11 experiment boundary

G11 mines recurring typed two-edge paths directly from ground observations, without target rules or task-specific target names. It proposes (but does not promote) reusable intermediate predicates. Frequency is only a candidate signal, not proof of usefulness or truth. The first implementation is quadratic and bounded. See the G11 report.

## G10 experiment boundary

G10 measures whether G9 factoring reduces deterministic join attempts while preserving the original predicate vocabulary's exact closure. The benchmark varies the number of procedures reusing the same prefix. It reports operation counts, not hardware speed, memory, energy, or universal abstraction benefit. See the G10 report.

## G9 experiment boundary

G9 searches for a common ordered proper prefix across multiple learned chain rules for distinct targets. It defines one typed intermediate predicate from that prefix and rewrites each procedure to reuse it. This is bounded relational common-subexpression factoring, not unrestricted concept invention. See the G9 report for its test protocol and limitations.

## G8 experiment boundary

G8 compares the existing G6 chain and G7 connected-graph learners on identical evidence under a shared resource budget. It selects an exact-fitting representation only when both searches complete; incomplete search yields no winner. This is selection among two predefined grammars, not open-ended representation invention. See the G8 report for the protocol and limitations.

## G8 experiment boundary

G8 compares the existing G6 chain and G7 connected-graph learners on identical evidence under a shared resource budget. It selects an exact-fitting representation only when both searches complete; incomplete search yields no winner. This is selection among two predefined grammars, not open-ended representation invention. See the G8 report for the protocol and limitations.

## G7 experiment boundary

G7 introduces a separate bounded learner that enumerates connected typed binary relational body graphs. Unlike G6's linear chains, variables may be shared across multiple atoms, allowing triangular constraints and branching structures. The initial tests use two synthetic task families where a target relation requires three simultaneous relations forming a triangle. The induced procedure is evaluated on disjoint held-out entity identifiers. This is still a fixed-size graph-pattern grammar, not general relational program synthesis. See the G7 report for the exact protocol and limitations.

## G6 experiment boundary

G6 adds a separate bounded learner that searches configurable-length chains of typed binary relations (default range two to three links), with both argument orientations. It discovers a three-link rule from positive and negative examples in two synthetic task families and transfers it to disjoint held-out entity sets. G3's fixed two-link learner cannot fit the same three-link target. When a shorter exact rule is available, it is ranked ahead of longer exact candidates. This remains a linear-chain grammar, not general program induction. See the G6 report for details and limitations.

## G5 experiment boundary

G5 evaluates the existing two-link learner on 12 independently generated train/validation/test trials across three predicate/type families. Entity identifiers are disjoint across splits. The induced rule achieved precision, recall and F1 of 1.0 on every generated held-out test; an exact-example memorizer had zero held-out recall. This supports transfer within the deliberately implemented two-link grammar only. See the G5 report for the protocol, baselines and limitations.

## G3 experiment boundary

G3 searches a deliberately limited grammar of two-link compositions between typed binary relations. It proposes candidate rules, evaluates them against positive and negative examples, and applies an accepted candidate to new entity names without target labels. It does not yet discover arbitrary programs, language meanings, recursive concepts, causal laws, or unrestricted procedures. Candidate proposals are not automatically promoted into durable memory.

- Contrastive evidence acquisition and durable candidate revision/promotion; G12 evaluates supplied labels but does not autonomously acquire them.

## Remaining implementation gaps

- Full truth-maintenance and belief revision across all supports, including safe fact deletion/retraction and conflict propagation.
- OS-enforced RAM, disk-I/O, file-descriptor and cancellation limits. DACS enforces logical payload/cache budgets, but those are not a substitute for measured OS-level memory and I/O enforcement.
- General natural-language understanding and generation. The current front end is a bounded controlled-language slice and must abstain outside its grammar.
- Broad semantic concept understanding. G41-G53 are bounded, typed and structured representation/event-learning experiments, not unrestricted concept acquisition.
- Mature programming competence, general tool-use authorization, autonomous research and production specialist scheduling. Specialist workers currently return proposals; the central controller retains commit authority.
- Full external dataset ingestion and learning across all sources. Hugging Face discovery now queries metadata across the 26 catalogue domains and caches metadata only; each source still needs licence, provenance, safety, privacy and schema review before any sample is acquired or ingested.
- Full-device CPU/RAM/energy/latency benchmarks for DACS and low-resource deployments.
- AI-assisted training. This is intentionally deferred; no AI teacher or AI-assisted training run is launched by this work.
- A fully integrated user-facing assistant with robust open-domain conversation and broad competence.

DACS v2 now provides metadata-only resource selection, dependency-aware lazy loading, cold/warm/hot residency, bounded JSONL streaming, access auditing and task-scoped release. `UnifiedCognitiveRuntime` coordinates DACS, G40 plan selection, G37 execution/episodic memory, G38 working memory, G39 consolidation and optional proposal-only specialists under a shared budget. Adaptive learned routing and speculative prefetch remain gated on measured evidence.

The identity bootstrap seed is stored at [curriculum/identity_bootstrap.json](curriculum/identity_bootstrap.json), with its tokenized form at [curriculum/identity_bootstrap.tokens.json](curriculum/identity_bootstrap.tokens.json). The proposed stack acronym is **ADUSC — Autonomous Developmental Unified Symbolic Cognition**. Its runtime name template remains `ADUSC-{SUCCESSFUL_DEPLOYMENT_TRIAL}-350M`; the trial number is intentionally unassigned until a successful deployment exists, and 350M is a provisional CCU capacity-equivalent target, not neural-network weights. Tokenization is preparation only; training has not started.

## Next development sequence

1. Complete the pre-training foundations: task/intent frames, real curriculum ingestion, unified compute/control contracts, memory consolidation and permission boundaries.
2. Expand variable-size relational structures and adversarial/noisy curricula; measure search scaling and transfer beyond synthetic families.
3. Add cross-representation transfer, controlled language composition and tool-use competence against deterministic mock tools.
4. Benchmark CPU/RAM/energy/latency on representative hardware and validate a bounded unattended runner.

The system must earn each capability through reproducible tests. A green CI run means the implemented tests passed—not that the architecture's larger research hypothesis has been proven.


Next research protocol: [G23 — deceptive sources, sparse anchors and group-aware evidence](research/G23_DECEPTIVE_SOURCES_AND_GROUP_AWARE_EVIDENCE.md).


## G32 — Branching relational learning

G32 integrates the existing connected relational body-graph inducer into the durable learning lifecycle and resumable multi-domain session. It acquires provenance-linked experience, enforces disjoint train/validation labels and entities, uses bounded graph search, rejects ambiguous minimum-size candidates, validates on held-out entities, promotes through the shared relational procedure adapter, and reopens/replays the stored procedure. The session runner now supports four episode families: arithmetic, n-ary integer expressions, linear relational chains, and branching relational graphs.

G32 is a bounded symbolic capability over supplied typed facts—not natural-language understanding, raw dataset ingestion, or general intelligence. Its graph search is combinatorial and must be constrained by explicit candidate, step, and wall-time budgets. CI verification is pending for the latest commit.


## Pre-training foundations and runtime contract

The architecture-wide inventory of what must be in place before broad training is now documented in [PRETRAINING_FOUNDATIONS_AND_RUNTIME_CONTRACT.md](research/PRETRAINING_FOUNDATIONS_AND_RUNTIME_CONTRACT.md). It covers the compute substrate, experience/data ingestion, intent and task interpretation, shared representations, memory, cognitive control, learning objectives, evaluation, safety, and runtime/deployment. It explicitly separates implemented mechanisms from design-only or missing subsystems.

G32 branching relational learning is verified in run 52319394591. G27 cumulative step/candidate/record/wall-time budgets are now persisted across session resumes. The latest full workflow run 52320679865 completed successfully: 174 tests passed, G19–G23 benchmarks passed, and the bounded G27 session experiment passed. This remains a narrow symbolic training prototype; the new foundations document records the blockers to broader training and interactive autonomy.


## G33 — Bounded curriculum stream intake

G33 extends G25's metadata-only gate with a bounded JSONL stream adapter. It verifies the approved raw-stream SHA-256, enforces line/total-byte limits, requires per-record safety review and personal-data clearance, validates a strict record schema, quarantines malformed records, rejects duplicate IDs/content, and preserves source locators. Accepted records still require deterministic group-disjoint splitting and a domain-specific learner; ingestion alone is not learning. See [G33 stream intake](research/PRETRAINING_FOUNDATIONS_AND_RUNTIME_CONTRACT.md) for the broader data-pipeline contract. CI verification: run 52321057991 passed with 181 tests and all benchmark/session workflow steps successful.


## G34 — Typed task-intent frame

G34 adds a typed interpretation contract for speech act, task family, desired outcome, constraints, context references, evidence spans, confidence basis, ambiguity and proposed permission scope. The resolver abstains or requests clarification when confidence is weak or plausible candidates materially disagree. It never grants execution permission: a separate authorization layer is required before side effects. This is an internal contract, not a natural-language parser or evidence of natural-language understanding. See [G34 report](research/G34_TYPED_TASK_INTENT_FRAME.md).


## G35 — Unified cognitive operation runtime

G35 introduces a typed, deterministic operation-graph executor. Explicitly registered trusted handlers receive typed inputs, produce typed outputs, preserve provenance, account declared resource costs, and emit replay-stable traces. Graphs stop on failure, budget exhaustion, or unauthorized effects. External effects are denied by default and require a separate explicit policy. This is the shared execution contract, not yet an autonomous planner or natural-language understanding system. See [G35 report](research/G35_UNIFIED_COGNITIVE_OPERATION_RUNTIME.md).


## G36 — Core inference in the shared runtime

G36 registers the existing G1 forward-chaining and G2 semi-naive inference engines as typed operations in the G35 runtime. Both now receive the executor's shared resource budget and return explicit completion summaries. A paired test verifies that they agree on the same relational closure and respect the common budget. This is integration of existing narrow relational reasoning, not general reasoning. See [G36 report](research/G36_CORE_INFERENCE_RUNTIME_INTEGRATION.md).


| G40 | Bounded deterministic selection and failure-triggered revision among caller-supplied typed G35 plans; persistent strategy observations remain audit-only | 10 G40 tests; full CI verification pending |


## G42 — Cross-domain relational concept alignment

G42 compares typed relational rules from distinct domains by canonical variable-role topology. It preserves head/body arities, ordered body positions, variable sharing, and within-domain type-equivalence patterns while abstracting away predicate names, variable names, context labels, and concrete type names. Matching structures produce a reviewable structural-concept proposal with each domain's original predicate mapping. Constants and body-order permutations are deliberately unsupported. This is structural analogy discovery, not proof of semantic equivalence or successful transfer; no rules or memory are rewritten. See [G42 report](research/G42_CROSS_DOMAIN_RELATIONAL_CONCEPT_ALIGNMENT.md). Seven G42 tests were added. The full G0–G42 regression workflow passed: 272 tests and 3 subtests, with G19–G23 benchmarks and the bounded G27 session experiment also successful. See [run 52482115229](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52482115229).

## Latest regression verification — 2026-12-29

The G0–G42 workflow passed on tested commit `3eb4c62d352a37fa9c79f159e926cdb43d6959a4`: **272 tests passed, 3 subtests passed**. G19–G23 benchmark steps and the bounded G27 restartable session experiment passed. [GitHub Actions run 52482115229](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52482115229).


The G0–G41 GitHub Actions workflow passed on commit
[6fd688fc1ba65ef8f85fb4a35edb363ee1179bbc](https://github.com/samzthedesigner-hue/Gaifia/commit/6fd688fc1ba65ef8f85fb4a35edb363ee1179bbc):
**265 tests passed, 3 subtests passed**, with the G19–G23 benchmark steps and
the bounded, restartable G27 session experiment also successful. The run is
[52481598977](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52481598977).


## G43 — Evidence-tested analogical relational transfer

G43 takes a structural concept proposal from G42 and tests whether a source-domain rule can be projected into a distinct target domain. It maps source predicates and concrete variable types through G42's abstract role mapping, then evaluates the projected rule independently against caller-designated target cases using the bounded G1 inference engine. Positive and negative cases are both required; false positives, false negatives, and budget-incomplete runs are reported explicitly. Target labels cannot be supplied as inference facts. The result validates only the supplied cases: their independence, provenance, representativeness and label quality remain the caller's responsibility. G43 does not automatically promote or rewrite persistent knowledge. See [G43 report](research/G43_EVIDENCE_TESTED_ANALOGICAL_TRANSFER.md). Eight tests cover projection, transfer outcomes, label leakage, source alignment, context isolation and budget exhaustion.


## Latest G0–G43 verification — 2026-12-29

The complete G0–G43 regression passed on code commit `4beb4526e83ee9773edff78974d39c2fd0efc4fc`: **280 tests passed, 3 subtests passed, 0 failures**. The paired G19–G23 benchmarks and bounded G27 restartable-session experiment also passed. [GitHub Actions run 52494367144](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52494367144).

## G44 — Compositional concept construction

G44 extends G41's single-feature concept discovery by composing multiple typed feature conditions into bounded conjunctions. It enumerates candidate conjunctions deterministically, checks exact separation on training entities, then tests each surviving candidate against a disjoint held-out entity set. False positives and false negatives are retained for rejected hypotheses; search-budget and output-limit exhaustion are reported as incomplete. Redundant supersets of already accepted simpler conjunctions are skipped. Results are proposals only: G44 does not extract features from raw language, establish feature semantics or causality, validate the caller's labels/provenance, or promote concepts into active memory. See [G44 report](research/G44_COMPOSITIONAL_CONCEPT_CONSTRUCTION.md).

## Latest G0–G44 verification — 2026-12-29

The full regression workflow passed on commit `861be991048089a2e6218e2c01dd07cc14dcddb5`: **288 tests passed, 3 subtests passed, 0 failures**. The G19–G23 evidence benchmarks and bounded G27 restartable-session experiment also passed. [GitHub Actions run 52494935813](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52494935813).


## G45 — Autonomous representation construction

G45 constructs pairwise equality relations between same-typed features and ordering relations between numeric features, then compares the original and derived representation spaces using G41 on disjoint held-out entities. Only a completed representation with at least one held-out-exact hypothesis can be selected. A completed candidate can be persisted as a reviewable `representation_candidate` record with provenance and evidence digests; promotion and execution remain explicitly unauthorized. This is a bounded structured-feature experiment, not raw-language understanding or unrestricted operator invention. See [G45 report](research/G45_AUTONOMOUS_REPRESENTATION_CONSTRUCTION.md).

## G45 — Bounded representation construction and evaluation

G45 constructs explicit pairwise relational features (categorical equality and numeric order) from supplied structured observations, compares the original and derived views using G41, and selects only a completed representation whose candidate concept generalizes exactly to the supplied disjoint held-out entities. A selected result can be persisted as a reviewable `representation_candidate` with provenance and evidence digests; promotion and execution remain unauthorized. The mechanism uses a bounded, inspectable operator grammar rather than arbitrary code generation. It does not parse raw language, discover features from unstructured data, infer causality, or establish broad semantic understanding. See [G45 research report](research/G45_BOUNDED_REPRESENTATION_CONSTRUCTION.md).

## Latest G0–G45 verification — 2026-12-29

The full regression workflow passed on code commit `f4b4d6c580890239d6037cd566947f60b2fe4d89`: **295 tests passed, 3 subtests passed, 0 failures**. The paired G19–G23 evidence benchmarks and bounded G27 restartable-session experiment also passed. [GitHub Actions run 52495531785](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52495531785).


## Latest G0–G45 verification — 2026-12-29

The complete regression workflow passed on code commit `03ae3e2057a300d916c20fb812ffdcc3862f2913`: **297 tests passed, 3 subtests passed, 0 failures**. The G19–G23 evidence benchmarks and bounded G27 restartable-session experiment also passed. [GitHub Actions run 52495668647](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52495668647). The current main branch includes subsequent documentation-only updates.


## G46 — Sealed final evaluation for constructed representations

G46 separates representation selection from final performance reporting. G45 receives only training and validation partitions: training supplies candidate construction and validation selects the representation and one deterministic hypothesis. A third, globally identity-disjoint final-test partition is then evaluated once against that frozen hypothesis. False positives, false negatives, accuracy and partition digests are reported; final-test failures never trigger reselection. This closes an evaluation-protocol weakness where repeatedly selecting on a "held-out" set can turn it into validation data. The caller remains responsible for genuine provenance, independence and representativeness; digests and ID checks cannot prove those properties. G46 still operates on supplied structured features and is not raw-language understanding or semantic memory promotion. See [G46 report](research/G46_SEALED_REPRESENTATION_EVALUATION.md).


## Latest G0–G46 verification — 2026-12-29

The full deterministic regression workflow passed on code commit `772c7a33015d73f262e4c1134151fe6872f85ce9`: **302 tests passed, 3 subtests passed, 0 failures**. The G19–G23 evidence benchmarks and bounded G27 restartable-session experiment also passed. [GitHub Actions run 52497275590](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52497275590).


## G47 — Experience-to-representation construction

G47 accepts ordered event episodes and derives fixed, task-neutral structural descriptors from the traces: event/actor/action counts, repetition, transitions, duration and simple ordering/identity properties. The same deterministic transformation is applied to training, validation and sealed final-test episodes; G46 controls representation selection and one-time final evaluation. Episode identities must be globally disjoint, event IDs unique within episodes, timestamps strictly increasing, and computation is budgeted. Action and actor tokens are treated as opaque symbols. This is a step beyond caller-supplied scalar feature tables, but the event schema, descriptor grammar and labels are still supplied/designated by humans. It does not infer event meaning, goals, causal structure or language, and does not promote discoveries into semantic memory. See [G47 report](research/G47_EXPERIENCE_TO_REPRESENTATION_CONSTRUCTION.md).


## Latest G0–G47 verification — 2026-12-29

The full deterministic regression workflow passed on code commit `7112191af0bce189b320cec2bfcb1b14af209afc`: **308 tests passed, 3 subtests passed, 0 failures**. The paired G19–G23 evidence benchmarks and bounded G27 restart/resume experiment also passed. [GitHub Actions run 52498165994](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52498165994).


## G48 — Label-blind temporal motif induction

G48 mines recurring contiguous action subsequences from training event traces without reading episode labels. The frozen motif vocabulary is converted into occurrence features and evaluated through G46's training/validation/sealed-test protocol. This is a first learned temporal representation from event streams, but the search grammar is fixed to contiguous action-token sequences; it does not infer action meaning, goals or causality. See [G48 report](research/G48_LABEL_BLIND_TEMPORAL_MOTIF_INDUCTION.md).

## G49 — Symbol-invariant temporal role-pattern induction

G49 canonicalizes each temporal window by first-occurrence identity, so renamed traces can share an abstract equality/repetition pattern without a translation dictionary. Motifs are mined from training only and evaluated with G46's sealed final test. This establishes a narrow structural invariant, not semantic role understanding; unrelated sequences can share the same equality pattern. See [G49 report](research/G49_SYMBOL_INVARIANT_TEMPORAL_ROLE_PATTERNS.md).

## Latest G0–G49 verification — 2026-12-29

The full deterministic regression workflow passed on commit `742dd7ab1d56aa9fe7a1f7b8715c322465e73e95`. The G19–G23 benchmark steps and bounded G27 restart/resume experiment also completed successfully. [GitHub Actions run 52509421031](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52509421031). This verifies the implemented tests and bounded experiments only; it does not prove general intelligence or the desired learning architecture.


## G50 — Compositional event-structure discovery

G50 composes actor continuity, action identity/repetition and temporal order into canonical event-window structures. Actor and action symbols are independently renamed to local roles, allowing structurally equivalent experiences to match across different vocabularies. Mining is training-only, resource-bounded and evaluated with G46's sealed final-test protocol. It abstains when no recurring pattern is found. This is a fixed grammar over structured event records, not semantic understanding or causal reasoning. See [G50 report](research/G50_COMPOSITIONAL_EVENT_STRUCTURE_DISCOVERY.md).


## G0–G50 verification — 2026-12-29

The full deterministic regression workflow passed on commit `2af3271febf63711a170ebb7f0344c4fd38c1aba`, including the G50 event-structure tests and the existing paired benchmarks and bounded G27 restart/resume experiment. [GitHub Actions run 52510136934](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52510136934). This confirms implementation tests, not general intelligence.


## G51 — Non-local event-dependency discovery

G51 discovers bounded relationships between ordered, non-adjacent event endpoints. Candidate patterns preserve actor-identity repetition, action-identity repetition and exact intervening-event distance while abstracting literal symbols. The vocabulary is mined from training episodes only, frozen for all partitions, and evaluated through G46's validation-selected, sealed-final-test protocol. Multiple structural explanations compete; insufficient support and resource exhaustion cause abstention. These are temporal correlations, not causal claims. See [G51 report](research/G51_NONLOCAL_EVENT_DEPENDENCY_DISCOVERY.md).


## Latest G0–G53 verification — 2026-12-29

The complete deterministic G0–G53 regression passed on commit `2ab6da579be50212a18085a8a8caa47bc1ebc8e8`: **334 tests passed, 3 subtests passed, 0 failures**. The paired G19–G23 evidence benchmarks and bounded G27 restart/resume experiment also passed. [GitHub Actions run 52510839886](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52510839886). This verifies the implemented tests and bounded experiments, not general intelligence.


## G52 — Competing explanations and evidence-based rejection

G52 creates explicit competing presence/absence explanations from G51's training-only non-local event relations. It records true/false positive and negative episode IDs, rejects candidates that exceed a configurable training-contradiction threshold, compares survivors on validation, and evaluates one frozen selection on G46's sealed final test. Rejected alternatives and their counterevidence remain inspectable. This is supervised structural hypothesis comparison, not causal discovery or semantic understanding. See [G52 report](research/G52_COMPETING_EXPLANATIONS_AND_REJECTION.md).


## Latest G0–G53 verification — 2026-12-29

The complete deterministic G0–G53 regression passed on commit `adfffa19a81e2d145606699aad7aba7383addd9c`: **341 tests passed, 3 subtests passed, 0 failures**. The paired G19–G23 evidence benchmarks and bounded G27 restart/resume experiment also passed. [GitHub Actions run 52512160719](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52512160719). This verifies the implemented tests and bounded experiments, not general intelligence.


## G53 — Intervention-paired counterfactual sensitivity

G53 evaluates explicitly randomized matched control/treatment event pairs. It mines non-local structural relations from training arms only, tests whether frozen relations change between intervention arms, and checks whether those changes predict observed outcome changes. Training/validation selection and sealed final-test evaluation use G46. It records pair-level counterevidence and abstains when coverage or budgets are insufficient. Randomization is caller-attested; the result is intervention sensitivity, not proof of causal mediation or a causal mechanism. See [G53 report](research/G53_INTERVENTION_PAIRED_COUNTERFACTUAL_SENSITIVITY.md).


## Latest G0–G53 verification — 2026-12-29

The complete deterministic G0–G53 regression passed on tested commit `3d458ad948d9cfd5de0a44f8157d82651ad5fc9d`: **349 tests passed, 3 subtests passed, 0 failures**. The paired G19–G23 evidence benchmarks and bounded G27 restart/resume experiment also passed. [GitHub Actions run 52512839226](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52512839226). This verifies the implemented tests and bounded experiments, not general intelligence or causal identification.


## F2 — First controlled compositional language slice

Added `gaifia/language_frontend.py` and `tests/test_language_frontend.py`. The bounded parser handles relational propositions, scoped negation, wh/yes-no questions, explicit request constructions and two-clause conditionals; it preserves token/evidence offsets and abstains outside its grammar. Parsed interpretations feed the existing G34 contract and never grant execution permission. This is a measured bootstrapping slice, **not** general-English understanding, a learned lexicon, full grammar, dialogue tracking or calibrated confidence. See [F2 controlled language slice](research/F2_CONTROLLED_LANGUAGE_SLICE.md). CI verification is pending.

## Android release preparation

GitHub Actions validation and Android build workflows are manual-only; pushing commits does not start them. When the source and tests are ready, run **Gaifia Android release APK** from the Actions tab and select the intended tag. It runs the Python regression suite and Android lifecycle unit tests, builds the arm64 installable APK, verifies its package/ABI, and publishes the APK plus SHA-256 checksum to a GitHub Release.

The current release workflow publishes the installable debug-signed Android build. A stable production signing identity must be supplied through protected GitHub Actions secrets before distributing updates that need to install over an existing production-signed app.
