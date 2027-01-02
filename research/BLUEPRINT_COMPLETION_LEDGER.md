# Gaifia Blueprint Completion Ledger

Purpose: Complete the authoritative Gaifia cognitive architecture and mobile/runtime blueprint before beginning the separate post-blueprint capability programme.

Explicit exclusion: AI-assisted training in which an external AI teacher submits or curates datasets. This remains deferred by the founder's instruction. Ordinary governed dataset discovery, user-provided data, provider streaming, ingestion and Gaifia-native learning remain in scope.

Architecture constraints: one autonomous controller; one shared provenance-aware cognitive state; one learning system; demand-activated specialist workers; modular-monolith first; sequential execution before bounded parallelism; CPU-first; no Transformer, MoE, Mamba, pretrained weights, external LLM core, or downloaded model weights. Workers return proposals; only the coordinator can commit durable state.

## Verified implementation snapshot

| Area | Current evidence | Status |
|---|---|---|
| G0-G60 sequence | 447-test regression passed on commit 9a8463df7b35c7fa6ada73455c5db0941f6de40e | Implemented prototypes; not equivalent to all blueprint acceptance criteria |
| DACS v2 | Metadata catalogue, bounded dependency-aware activation, SHA-256 checks, cold/warm/hot residency, JSONL streaming, task-scoped release, cognitive-store resource synchronization and unified-runtime activation; mirrored Android | Core engine/runtime path implemented; provider-page streaming and device-scale profiling remain |
| Unified runtime | Coordinates DACS, planner, controller, workspace, consolidation and proposal-only workers | Partial; plan candidates/factories remain host supplied and no full natural-language agent loop exists |
| Specialist workers | Sequential proposal-only coordinator | Partial; task coverage, scheduling, cancellation, isolation and acceptance evidence remain |
| Shared memory views | One native persistent cognitive state with seven logical views; local-first learn/recall/unlearn/relearn; OS-backed inter-process file locking; multi-process writer tests; atomic snapshots and compare-and-swap | Partial; cross-view semantic quality, abrupt-process-death/power-loss qualification and device qualification remain |
| Training/data lifecycle | G55-G60 governance; G77 typed multidomain intake; G82 bounded HF streaming/search; G88 provider registry; G89 code-source adapters; G90 aligned audio/video records; G91 text/story/poetry/conversation adapters; G92 general-domain adapters; G93 programming task intake plus a restricted Python correctness learner; G85 D0 provider pipeline and D1-D5 stage adapters; Android mirrors | Partial; provider-specific fetchers, broad domain learners, general code synthesis/debugging, complete provider-to-D0-D5 execution and real reviewed campaign datasets remain |
| Android application UI | MainActivity provides eight lazily constructed pages (overview, cognitive, training, datasets/acquisition, memory, resources, evaluation and settings), persisted form state, page restoration and low-memory page eviction | Implemented at code level; accessibility and representative-device lifecycle verification remain |
| Android runtime lazy loading | DACS engine plus LazyPageStore-backed Android page construction | Implemented at code level; on-device memory/latency verification remains |
| External AI teacher/data submission | Deliberately deferred | Excluded as requested |
| Device-level performance | CI tests only; no representative phone endurance/memory/latency profile | Not verified |

## Completion order (blueprint only)

1. Application pages and UI lifecycle: replace the single long scrolling form with distinct pages for overview/status, cognitive runtime, training, datasets/acquisition, memory/knowledge, resource residency, evaluation/diagnostics and settings. Construct page content only on first visit; retain lightweight page state; release view trees and transient data when appropriate. Preserve training/service state across navigation and activity recreation. Add loading, empty, error, permission, offline and cancellation states, accessible navigation and Android back behavior. Verify on target Android device/API.

2. DACS and lazy resource lifecycle: finish end-to-end registration and activation of runtime resources, knowledge partitions, procedures, language constructions and curriculum resources. Prove metadata-only discovery, bounded dependency closure, integrity checks, byte budgets, warm/hot eviction, cold reload and task cleanup. Learned state must remain durable when a resident resource is evicted. Add concurrency/cancellation/restart tests and real phone RSS/CPU/latency/storage measurements. Keep provider datasets remote; stream bounded pages without mirroring full corpora.

3. Unified cognitive runtime: complete the single controller/scheduler path from input interpretation through inquiry, resource selection, planning, execution, evidence checking, memory revision, response and stop/abstain. Remove host-supplied plan dependence where the blueprint requires native selection. Enforce shared budgets and sequential workers initially.

4. Memory and knowledge: complete Gaifia's own native memory as core cognitive state. G87 now provides a direct local-first store-backed memory API with bounded recall and versioned learn/unlearn/relearn; qualify it and integrate it through the full cognitive runtime. Core storage, retention and recall must work locally without an external database, vector service or RAG dependency. Complete logical views over one authoritative provenance-aware store: working, episodic, semantic/conceptual, procedural, meta-procedural, lexical/constructional and evidence history. External databases/retrieval may only be optional supporting aids; their absence must not break core memory. Complete versioning, contradiction handling, learn → unlearn → relearn, dependency invalidation/recomputation, selective forgetting, consolidation, rollback and restart recovery. Prove cross-view consistency, durable recall and no knowledge loss on resource/cache eviction.

5. Learning and development: complete native acquisition, unlearning/revision, relearning, consolidation and transfer for blueprint-supported domains. Add missing domain schemas/adapters and held-out tests. Do not count observations, retrieved rows or failed validation as learned competence. Complete preference/judgement and meta-procedural learning where specified, with provenance, counterexamples and rollback. Maintain anti-forgetting regression and sealed evaluation.

6. Autonomy, inquiry and language interface: complete intent/comprehension coverage, clarification and abstention, autonomous question selection, hypothesis/evidence tracking, bounded plan formation and safe operation permissions. Keep language as an interface to shared cognition, not a separate chatbot brain. Test compositional language, context, corrections, ambiguity, causal/counterfactual reasoning and transfer at declared coverage.

7. Portability, safeguards and qualification: complete portable cognitive-state export/import, integrity/version compatibility, recovery and resource-bounded execution. Complete security review, permissions, audit logs, cancellation, failure isolation and protected kernel boundaries. Run full regression, blueprint acceptance suite, Android arm64 build, target-device tests, endurance and resource benchmarks.

## Definition of done

A blueprint item is complete only when code is integrated into the authoritative Gaifia repository, mirrored to Android where required, covered by tests, included in full regression, and verified in the relevant runtime. Research notes, UI labels, metadata discovery, an isolated passing unit test, or a successful APK build do not establish completion.

The post-blueprint work programme starts only after the blueprint ledger is closed. The external-AI dataset-teacher workflow remains excluded until separately requested.

## Run 1 implementation evidence (2027-01-01)

### Implemented in this run
- Replaced the single-screen app shell with eight separately navigable sections: Overview, Cognitive, Training, Datasets, Memory, Resources, Evaluation, and Settings.
- Each page is constructed on first visit through `LazyPageStore`; returning to a page reuses its view for the Activity lifetime. The selected page is restored after Activity recreation, Android back returns to Overview, and the page strip is horizontally scrollable on narrow phones.
- Added JVM unit tests proving pages are not constructed at startup, each page is constructed once, and visiting one page does not instantiate the others.
- Added a resource-safe JSONL line reader to all three DACS copies. It uses `readline(max_line_bytes + 1)`, so oversized lines are rejected before an unbounded line allocation; existing integrity, byte, and record budgets remain in force.
- Added a regression test for oversized JSONL lines and mirrored the test into the Android asset test bundle.

### CI evidence
- G0–G60 regression on commit `86a8ae7ea27c3a1176d7864d3520dc1c7864c2d5`: **448 passed**, including the new DACS line-bound test; paired G19–G23 and G27 checks also passed.
- Android arm64 debug APK compilation and lazy-page JVM unit tests passed on commit `f587408b79649b11b028a7ed53b3c92548711958`; final APK verification and artifact upload were still running at the time of this ledger update.
- No target-device interaction, memory, latency, thermal, or endurance qualification has yet been claimed.

### Still open within Run 1
- The DACS stream currently verifies and streams local immutable JSONL resources; provider-native remote streaming directly into governed learners is not yet integrated. The existing Hugging Face file-download path therefore remains a known gap against the no-corpus-download requirement.
- The unified runtime still relies on trusted host-supplied plan candidates/factories. Full intent-to-inquiry-to-plan autonomy is not yet implemented.
- The complete shared memory-view lifecycle and cross-view consistency remain unqualified.

This is progress evidence, not a declaration that Run 1 or the blueprint is complete.


### Additional Run 1 implementation evidence
- Added a read-only memory inventory to the Android memory page. It reports record kinds, provenance source kinds, statuses, dependency-edge count and total records from the one durable store; it explicitly does not claim all logical memory views are complete.
- Added tests proving the inventory is read-only and reports the shared store correctly.
- Runtime inspection now reports the unified runtime and trusted operation catalogue as available while explicitly disclosing that autonomous plan generation is not implemented and host-supplied candidates are still required.
- Latest regression after the memory inventory addition: **449 passed** on commit `2c54b051a3716add803d40878ec0620a9cc7693c`. The subsequent runtime-status reporting tests are queued/running separately.
- Android arm64 APK build, lazy-page JVM tests, APK verification and artifact upload all passed on commit `2c54b051a3716add803d40878ec0620a9cc7693c`.

### Run 1 boundary
Run 1 is focused on completing the application/navigation and bounded DACS foundation plus the first integration/observability layer. Provider-native dataset streaming, autonomous plan generation, full memory-view lifecycle, and developmental learning breadth remain explicit work items for the next implementation wave. No claim is made that those items are already complete.


### Final Run 1 page-lifecycle hardening
- Added memory-pressure release: when Android reports `TRIM_MEMORY_RUNNING_LOW` or worse, non-current page views are released from the lazy page store.
- Added form-state preservation for dataset/acquisition inputs, selected local dataset file, review flags, resource type, and training-window controls. HF tokens are not copied into this UI-state store; the encrypted token store remains authoritative.
- Added a unit test proving released pages can be lazily recreated while the retained current page keeps its instance.
- Latest Android CI on commit `a2a0d6dd2010cbdd83eb22fdcd2980b0da1ec763`: arm64 APK build passed, lazy page lifecycle unit tests passed, APK verification passed, artifact upload passed. Workflow post-job cleanup was still finishing at the time of this note.
- Latest full Python regression on the same commit: **450 passed**, including G0–G60 and the paired G19–G23/G27 checks.

Run 1 is limited to the first implementation wave. The remaining blueprint work is deliberately held for Run 2; outside-blueprint features and the optional external-AI teacher remain untouched.

### Run 1 DACS catalogue integration and final CI evidence
- Added an Android resource-page action to inspect the DACS metadata catalogue without loading resource payloads into memory.
- Added a read-only Python inspection bridge reporting resource identity, immutable version, digest, byte size, scope, dependencies, domain/task tags, status and current residency.
- Added regression coverage proving catalogue inspection leaves warm/hot residency empty and does not open payloads.
- Full G0–G60 regression on commit `c3b50a2187c86e0611b38a4ab8dca0bad140ac61`: **451 passed**, with paired G19–G23 and G27 experiments successful.
- Android arm64 APK build, lazy-page lifecycle unit tests, APK verification and artifact upload passed on the same commit.
- This remains the first implementation wave only. Remote provider-to-learner streaming, native autonomous plan generation, full logical memory views, broader developmental learning, and the remaining blueprint phases are reserved for Run 2.

## Run 2 implementation evidence (2027-01-01 — in progress)

### Provider-native acquisition and learning
- Added revision-pinned Hugging Face dataset-server pagination with bounded pages, strict response-byte limits, record limits, optional bearer-token authorization, and metadata-only dataset-card inspection.
- The remote learner verifies the provider's current immutable revision and requires the submitted licence ID to match the provider dataset card before reading rows. Explicit safety/privacy/benchmark/rights review is required before any provider request.
- Integrated provider rows directly into G25/G33-governed typed curriculum intake and registered on-device learners, including arithmetic/n-ary/relational tasks and the controlled-language/Python-structure auxiliary adapters. The remote adapter accepts structured curriculum rows with experience_id, group_id, and JSON content; it does not claim unrestricted raw-text learning.
- Remote slices are bounded to 200 rows from the Android UI, at most 1 MiB per provider page and 16 MiB total normalized-row bytes per slice to reduce phone memory pressure. No dataset corpus file is written. A small integrity-protected cursor stores only dataset pin and offsets; it advances only after the corresponding learning session completes, so interrupted sessions replay the same slice rather than silently skipping unconsumed data.
- Removed the Android full-file Hugging Face JSONL download path and replaced it with a direct provider-stream-and-train action. Local user-selected dataset imports remain separately supported.

### Shared memory and native planning
- Added seven logical memory views—working, episodic, semantic, procedural, meta-procedural, lexical and inquiry/evidence history—over the same authoritative PersistentCognitiveStore; these are indexes, not duplicated stores.
- Added atomic multi-record status transitions, transitive dependency invalidation on retraction, explicit claim-key/polarity contradiction detection, dependency-repair mapping and a recomputation queue that only releases derived records after prerequisites are repaired. The Android memory page exposes all seven views.
- Integrated the shared memory facade into the unified runtime.
- Added bounded native plan synthesis from registered pure operation contracts. Typed bindings can be derived from active shared-memory records and activated DACS resources with provenance attached; explicit typed bindings remain supported. Host-supplied plan candidates are no longer required for supported task families.
- Added native inquiry when a safe operation exists but typed evidence is missing. It asks for the minimum missing typed inputs and persists clarification questions in the task workspace; it does not invent values or infer typed bindings from unrestricted raw language.

### CI evidence
- G0–G60 regression on commit bec040c85481144f58eaaaf65a11b7d9e4f4ed64: 481 passed.
- The corresponding Android arm64 build, lazy-page lifecycle tests, APK verification and artifact upload are still running; no Android build pass is claimed in this entry.

### Remaining Run 2 work
- Natural-language-to-typed-binding comprehension, broader inquiry/hypothesis/evidence loops, and general compositional language remain incomplete.
- Added an atomic procedure-revision gate for unlearning/relearning: it requires a newer validated procedure, a sealed cross-domain held-out report, evidence dependencies, leakage-free results, an anti-forgetting pass and a minimum transfer score. Independent evaluator attestation and automatic report production remain open. Broader learning breadth, more domains and wider sealed-evaluation coverage remain open.
- Portable cognitive-state export/import is now implemented with integrity and compatibility checks; offline held-out inference after import, broader recovery qualification, security review, full worker failure-isolation qualification and target-device resource/endurance benchmarks remain open.
- The external-AI teacher and external dataset curation workflow remain excluded as requested.

This is Run 2 progress evidence only. It does not close Run 2 or the full blueprint.


### Additional Run 2 implementation and CI evidence
- Added a unified controlled-language text entry point that parses supported constructions and passes them into the shared runtime. Unsupported/ambiguous utterances remain abstentions; general-English comprehension is not claimed.
- Added native inquiry from safe registered operation contracts. When no plan can run because typed evidence is missing, Gaifia asks for the minimum required typed inputs and persists those questions in the task workspace. It does not invent values or treat raw text as typed evidence.
- Added atomic cognitive-record revision. The corrected record, prior-record retraction, and transitive dependent disputes are committed in one durable snapshot; the replacement carries an audit-only supersedes link and independent provenance.
- Added portable checkpoint import with archive size/count limits, traversal/symlink rejection, runtime-source SHA-256 verification, cognitive snapshot integrity validation, and bounded metadata restoration. Android now exposes this through Settings. Runtime code is verified but not installed; dataset corpora are not restored.
- Moved explicit remote-dataset safety/privacy/rights review ahead of provider network access.
- Full G0–G60 regression on commit `3a37f2c6a9bffa70c6bd1fc373fc5a35c864530d`: **492 passed**, including paired G19–G23 and G27 experiments.
- Android arm64 APK build, lazy-page lifecycle tests, APK verification and artifact upload all passed on the same commit. This verifies the build and bundled tests only; no representative-phone runtime, memory, latency, thermal or endurance qualification is claimed.

Run 2 remains open. Broad natural-language comprehension, wider developmental learning and transfer, complete dependency recomputation/concurrent consistency, and target-device qualification remain incomplete.

### Portable cognitive-state qualification progress
- Added a schema-3 portable-state envelope around the authoritative cognitive store, with engine-compatibility metadata, nested integrity digests and atomic restore.
- Integrated the envelope into the existing Android portable checkpoint export/import flow. Import validates the envelope against the raw cognitive snapshot and the runtime source hashes before restoring state; runtime source is verified but never installed or executed. A regression also verifies that imported typed memory can feed the native planner offline; full held-out inference after import remains open.
- Portable checkpoints now exclude dataset corpora, raw external training-session journals and provider-stream cursors. Provider credentials are not exported; credential-like fields inside cognitive records are rejected. A destination device must re-pin the provider dataset and re-enter any required token.
- Added round-trip, tamper, incompatible-version, overwrite-protection, byte-limit, credential-exclusion and full checkpoint-package tests.
- G0–G60 regression on commit 9c5005a13a6b538200835b8414bfdc64fe21293d: 513 passed.
- Android arm64 build, lazy-page lifecycle tests, APK verification and artifact upload succeeded on commit 2f7a38affd8d235f8f88d2034a273aa21571308f. A later checkpoint-import confirmation UI change is awaiting its own build.

### Relearning and transfer gate
- Added a validated procedure revision manager and an atomic store transaction that retracts the old procedure, disputes all active transitive dependents, and commits the replacement procedure in one transaction.
- Promotion requires a newer procedure revision, active provenance-bound evidence, a sealed held-out transfer report, distinct source/target domains, at least four held-out examples, transfer score at or above 0.70, leakage-free evaluation and an anti-forgetting pass. The current gate validates the report contract but does not cryptographically attest the evaluator.
- Failure of any gate leaves the shared store unchanged. This is a promotion mechanism over validated learner output; it does not claim that broad transfer competence is already achieved.
- G0–G60 regression on commit 40f2ebc1d0353c1fd76cfdf11cd91d4b3852686e: 505 passed.


### Provider-native auxiliary learning and inquiry lifecycle update
- Extended the same bounded remote provider slice to the controlled-language construction and static Python AST adapters. Both use provenance-bound grouped examples and held-out validation; Python source is parsed as syntax and never executed. These adapters now work directly from the in-memory provider rows without writing a dataset corpus.
- Applied independent record-count, per-row and total-byte limits to the auxiliary adapter boundary. The remote stream cursor advances only when either the registered learning session or a validated auxiliary adapter run completes.
- Tightened native inquiry to ask only for missing inputs of a terminal operation matching the resolved task family. When a caller supplies the requested typed evidence and execution succeeds, the workspace closes its pending questions.
- G0–G60 regression on commit 2f03043af9ade5be4eb0319de6dab7ccd0547d3a: **506 passed**, including paired G19–G23 and G27 experiments.
- Android arm64 APK build, lazy-page lifecycle tests, APK verification and artifact upload passed on the same commit.

Run 2 remains in progress; no claim of broad natural-language or general programming mastery is made.

### Cooperative cancellation
- Added cancellation state and reason propagation to the shared ResourceBudget. The next step/candidate/record consumption raises BudgetExceeded, allowing planner and operation loops to stop cooperatively without consuming further budget.
- Added cancellation and invalid-reason regression tests. This does not yet establish complete Android background-service cancellation or bounded-parallel worker isolation.
- G0–G60 regression on commit 6d12bb43977bfc830900b6805d2817e2abffd122: 511 passed.


### Memory repair and selective-forgetting integration
- Added a dependency-aware recomputation queue. A disputed record becomes eligible only after every dependency is active or can be uniquely remapped through an active superseding revision. Recompute proceeds in dependency order; downstream records remain blocked until prerequisites are repaired.
- Memory revisions now reject missing or non-active dependencies. The recomputation queue and revision path preserve provenance, version history and audit links.
- Exposed selective forgetting through the phone API and a two-step confirmed Android memory-page action. It retracts the selected record and disputes active dependents while preserving the original audit record; it does not physically erase history.
- G0–G60 regression on commit 2535cd9173a7afd25000dd5eba71aed6e24aca7a: **511 passed**; paired G19–G23 and G27 experiments passed.
- Android arm64 APK build, lazy-page lifecycle tests, APK verification and artifact upload passed on commit 17d57f8d93b1250aae705bb8d5d566651f72d26e.

Run 2 is still open: broad language comprehension, wider transfer and developmental learning, high-contention concurrency stress, and target-device performance/endurance qualification remain unproven.

### Sequential specialist-worker failure isolation
- A failing worker now yields a failed proposal without preventing later permitted workers from running.
- A shared-budget cancellation yields a cancelled proposal and stops subsequent delegation. Workers remain proposal-only; the coordinator reports no durable-state mutation.
- Regression verifies both paths. Bounded parallel execution and read-only shared-state isolation are now covered below; target-device concurrency stress remains open.
- G0–G60 regression on commit 9c5005a13a6b538200835b8414bfdc64fe21293d: 513 passed.


### Unified runtime is now reachable from the Android app
- Added a phone-facing task endpoint that constructs the unified runtime, registers the trusted relational operations plus a bounded knowledge-explanation operation, parses supported utterances, and routes execution through the shared controller, planner, workspace, memory and DACS boundary.
- Added a cognitive task panel to the Android cognitive page. It displays the runtime result and accepts explicit typed knowledge evidence when the inquiry coordinator requests it. The endpoint uses no external LLM or network call; unsupported language remains an abstention.
- The app-facing regression verifies the full path: ask with missing evidence → persisted clarification question → supply typed evidence → execute → clear the pending question. It also verifies that previously stored, provenance-bound typed memory can answer without asking again.
- G0–G60 regression on commit cc8a156a671017c3e658b8b2997ba9d89d8cc32e: **529 passed**.
- Android arm64 APK build, lazy-page lifecycle tests, APK verification and artifact upload passed on the same commit.

This is a bounded, evidence-driven runtime entry point, not proof of general conversational intelligence. Run 2 remains in progress.

### Android unified cognitive task panel
- Added an interactive Cognitive page action that routes supported utterances through the unified controller rather than a chat/LLM wrapper.
- The phone adapter accepts explicit typed knowledge-resource and causal-model evidence. With no evidence it asks a typed clarification question; after evidence is supplied it executes through registered pure operations, records provenance and reuses persistent memory on subsequent requests. Causal explanations are limited to explicit supplied edges (maximum 128 edges, path depth 8, up to three paths) and return the evidence IDs for the bounded path; the system does not invent causal links. Phone input is capped at 512 utterance characters, 64 KiB typed JSON and 8 KiB per knowledge definition.
- Unsupported language remains an abstention. The phone path reports that no external LLM was used. Idempotent replay preserves only bounded JSON-safe pure outputs, and internal execution IDs are scoped to active typed memory so clarification or relearning can continue without colliding with an earlier attempt. This is a narrow verified task path, not general natural-language comprehension.
- Regression covers ask → typed evidence → execute, reuse of persisted typed memory without re-asking, bounded explicit causal-path explanation with evidence IDs, and abstention for unsupported language.
- G0–G60 regression on commit cc8a156a671017c3e658b8b2997ba9d89d8cc32e: 529 passed.

### Bounded parallel specialist execution
- Added an optional bounded-parallel coordinator (hard cap: four workers) while retaining sequential execution as the default.
- Shared ResourceBudget counters and cancellation are thread-safe. Each worker receives its own copy of a read-only shared-state snapshot and a per-worker step/candidate/record budget; workers can return proposals but cannot mutate durable memory.
- Worker failures are isolated; shared-budget cancellation stops queued work and is observed cooperatively by running workers. Results are normalized by worker ID for deterministic presentation.
- Regression covers concurrent execution, isolated state copies, per-worker budget enforcement, failure isolation, cancellation and global budget accounting. Android device contention and endurance qualification remain open.
- G0–G60 regression on commit 7b5f143e5f5e02bf711dd312a5c8ffc9eab83b1b: 527 passed.


### User-facing language realization and explicit learning consent
- Added a deterministic, evidence-bound language realizer for verified answers, clarification requests, and abstentions. It does not invent missing facts or claim general text generation.
- The Android cognitive task panel now supports optional typed knowledge persistence behind an unchecked-by-default consent checkbox. Without consent, supplied evidence is task-scoped; with consent, it is stored as a provenance-bound semantic memory record and reused by later tasks.
- Replacing active knowledge is blocked until the user selectively retracts/revises the existing record. Relearned records carry a supersedes link so dependent procedures can enter the recomputation queue and be repaired in order.
- New tasks receive distinct task identities; pending clarification continuations reuse the original task ID, while completed tasks do not block a later, fresh query.
- G0–G60 regression on commit 535074eb4beeff81fd7aa96d3826ca2b2668f172: **526 passed**.
- Android arm64 APK build, lazy-page lifecycle tests, APK verification and artifact upload passed on the same commit.

Run 2 remains open. The current language interface is a bounded controlled-grammar slice with deterministic realization, not unrestricted conversation or broad semantic understanding.


### Evidence-bounded causal path explanation
- Added parser support for common “Why does X cause Y?” constructions and pass the parsed compositional meaning into the typed runtime.
- Added a phone runtime operation that accepts a bounded causal graph with explicit evidence IDs, finds a cycle-free path with depth capped at eight, and verbalizes only the supplied mechanisms. Missing causal models trigger a clarification request; absent paths are reported as unsupported. No causal edge is inferred from correlation or invented.
- Removed remaining dynamic imports from the runtime scan targets; the static safety suite again verifies no dynamic code execution or pretrained-weight loader calls.
- G0–G60 regression on commit 9906ec95e2162369d561096135bd82ad29d319f3: **532 passed**.
- Android arm64 APK build, lazy-page lifecycle tests, APK verification and artifact upload passed on the same commit.

Counterfactual intervention, causal discovery, and broad causal-science mastery are not claimed. Run 2 remains open.


### Structural counterfactual intervention
- Added controlled “What if X were/was absent/present?” parsing.
- Added a typed Boolean structural-causal-model adapter. It requires explicit variables, acyclic all/any equations, evidence IDs, and a baseline assignment consistent with every equation. Interventions are evaluated by recomputing descendants in topological order; malformed, cyclic, or baseline-inconsistent models are rejected.
- This is a bounded structural-model counterfactual calculation, not causal discovery, probabilistic causal inference, or unrestricted scientific reasoning.
- G0–G60 regression on commit e8e0887d4cee1d4a1dac0917b2c1df6dc5b7ff2b: **536 passed**.
- Android arm64 APK build, lazy-page lifecycle tests, APK verification and artifact upload passed on commit b803e1e910be194b6c1cadd3f36524ab31d118e5.

Run 2 remains open; broad language understanding, general-purpose transfer, target-device qualification, and remaining integration/acceptance gates are not yet complete.

### Run 2 integration checkpoint and release preparation (2027-01-01)

- Added a bounded G42/G43 phone adapter for cross-domain relational-concept alignment and held-out target-case transfer validation. The adapter accepts typed source/target rules, caller-designated target cases, and pinned provenance; it reports false-positive/false-negative IDs and a digest. It does not claim independent evaluator attestation, automatic promotion, or general transfer mastery.
- Routed explicit analogy/transfer requests through the shared Android cognitive runtime and registered operation path. Transfer requests remain task-scoped and cannot be persisted as learned procedures.
- Normalized explicit counterfactual intervention polarity, including absent/not-present versus present states; unsupported constructions abstain. Structural-model validation rejects cyclic or baseline-inconsistent models and reports only caller-supplied evidence references.
- Hardened provider streaming: removed the public-cache directive, preserved optional bearer-token authorization for both immutable-revision verification and row pages, bounded metadata responses, rejected oversized responses, disabled redirects for fixed metadata endpoints, and capped search queries. Dataset rows are streamed in bounded pages; no corpus mirror is written.
- Added four-worker cap stress coverage for shared-budget accounting and per-worker state isolation.
- Mirrored all 75 Gaifia Python modules and all 86 root test modules into both Android Python and Android regression assets. Git blob comparison on this branch reports zero missing files and zero mismatches in either mirror.
- All workflows on this branch are manual-only. Added a manual arm64 GitHub Release workflow that runs the Python regression suite and Android lifecycle tests, builds and verifies the installable APK, and publishes the APK plus SHA-256 checksum. It uses the installable debug-signed variant; seamless production upgrades still require a persistent private signing keystore.
- No workflow has been triggered for these branch changes. The latest previously recorded full regression was 536 tests on the earlier main-branch commit; the new G42/G43 phone integration and final provider/mirror hardening have not yet been executed by CI. No current APK build is claimed.

Run 2 remains open. Broad natural-language comprehension, broader developmental learning and general cross-domain transfer, independent evaluator attestation, high-contention/device concurrency, and representative-phone performance/endurance qualification remain unproven. The external-AI teacher and dataset-curation workflow remains excluded as requested.

### Run 2 integration hardening and release preparation (2027-01-01)
- Normalized explicit counterfactual variable-state questions so negation is respected: `What if rain were absent?` and `What if rain were not present?` both map to an absent intervention; `present` maps to present. Unsupported predicates abstain. The parser never treats a hypothetical as observed evidence.
- The phone runtime's bounded counterfactual operation uses only a caller-supplied structural model (1–128 boolean variables and 1–128 acyclic equations), validates the baseline against each equation, applies the intervention, propagates equations in dependency order, and returns changed variables with caller-supplied evidence-reference labels. This is model-conditional reasoning, not autonomous causal discovery or proof that the supplied model is true.
- Fixed the Android provider-stream mirror: the app runtime now forwards the optional Hugging Face bearer token on immutable-revision verification and paginated row requests, matching the root implementation. Removed the incorrect public-cache request directive so authenticated responses are not explicitly marked for public caching. No dataset corpus is persisted.
- Mirrored the previously missing G54–G59 test modules into Android regression assets. Static Git blob comparison now reports exact parity across all root/app/asset Gaifia Python modules and all root/asset tests (zero mismatches).
- Bounded Android Hugging Face metadata responses to 2 MiB, rejected oversized declared or streamed responses, disabled redirects for the fixed metadata endpoints, and capped search queries at 256 characters.
- Added a four-worker stress test at the coordinator's hard concurrency cap. Each worker consumes 50 steps, shared accounting reaches exactly 200, workers mutate only private state copies, and authoritative state remains unchanged. This is not a substitute for target-device endurance testing.
- Clarified in code that a transfer-report digest detects tampering but is not an authenticity signature. Independent evaluator attestation remains open.
- Confirmed Android build and G0–G60 regression workflows are manual-only. The manual arm64 GitHub Release workflow runs the Python regression suite on Python 3.11 (matching Chaquopy), Android lifecycle unit tests, builds/verifies the installable APK, and publishes the APK plus SHA-256 checksum. It currently uses the installable debug-signed variant; production update continuity requires a stable signing keystore supplied as protected GitHub Actions secrets.
- No workflow was triggered by commits on the `run2-release-prep` branch. Main-branch automation was separately disabled in the current main history.

Run 2 remains open. Broad natural-language comprehension, broader developmental learning and cross-domain transfer, high-contention/device concurrency, and representative-device performance/endurance qualification still require implementation and/or measured evidence. No general intelligence or full blueprint completion claim is made.

### G42/G43 phone-runtime integration (2027-01-01)

- Added a typed phone adapter for two-domain relational-concept alignment and target-domain rule projection. It requires source and target rule structures, a pinned source identifier/revision/licence declaration, a target context, and 2–64 caller-designated target cases.
- Routed the explicit “Explain analogy transfer” construction through the unified cognitive runtime and the registered pure operation path. The runtime returns the projected rule, case-level false-positive/false-negative IDs, score, and a tamper-detection digest. Transfer evidence is task-scoped; the phone endpoint refuses persistence and no procedure is automatically promoted.
- Added end-to-end Android runtime regression for missing-evidence inquiry, typed request submission, held-out case validation, and no-auto-promotion behavior.
- The G42/G43 phone integration is committed and mirrored across root Python, Chaquopy Python, and Android source assets. Full mirror parity currently reports 75/75 Gaifia modules and 86/86 tests present in both Android mirrors, with zero blob mismatches.
- These latest G42/G43 integration changes have not yet been executed by CI because all workflows are intentionally manual-only. The latest historical full regression remains 536 passing tests on an earlier commit; it must not be represented as verification of this final merged tree.

Run 2 remains open. Broad natural-language comprehension, wider learning domains and general-purpose transfer, independent evaluator attestation, and representative-device performance/endurance qualification are still not established.

- Final release gate hardening: the manual Android release workflow now compares every root Gaifia module against both Android mirrors and every root test against the bundled Android test mirror byte-for-byte before building. Any missing, extra, or divergent file stops the release.



### Run 2 first-four-gap implementation wave (G61–G72; qualification pending)

- G61 adds a pinned, multi-turn dialogue evaluation harness covering task success, constraint following, unseen wording, intent, evidence fidelity, abstention, context retention, correction recovery, permissions, safety and D0 non-regression. It is an evaluator, not evidence that general English is understood.
- G62–G65 add provenance-bound pairwise preference data, a deterministic non-neural preference ranker, hard safety/permission gates, post-training evaluation, continual replay, anti-forgetting checks, resource bounds and rollback/provenance requirements. The learned preference policy remains narrow to its declared rubric and validated domain.
- G69 adds bounded discourse context for a small supported pronoun set, explicit correction marking, unique-antecedent resolution and abstention on ambiguous references. It does not claim broad natural-language comprehension.
- G70 adds explicit user/expert correction acquisition into the shared persistent cognitive store. A correction is only suggestible after three independent provenance sources agree; conflicting corrections remain unresolved. Retraction removes support and later independent evidence can relearn the construction. It does not silently train on retrieved rows or external AI-generated labels.
- G71 serializes each persistent-store read/write transaction with a re-entrant process lock, preventing lost updates among concurrent threads in one runtime. New stress tests exercise 80 concurrent inserts and 40 concurrent status updates with restart verification. This does not establish cross-process file locking or physical-device endurance.
- G72 adds a bounded sequential controller over registered pure-operation contracts. It asks for missing typed evidence one input slot at a time, rejects wrong-kind answers, stops when the contract is satisfiable, and never executes the operation itself. The native inquiry planner was corrected so one value cannot incorrectly satisfy multiple same-kind input slots.
- All new Python modules are mirrored byte-for-byte into Chaquopy and Android asset trees; new tests are mirrored into the Android regression bundle.
- The existing G61–G68 branch also includes staged D0–D5 orchestration, continual preference replay, resource profiling, and fail-closed release qualification with independent Ed25519 attestation requirements.

This wave is not marked complete until the latest branch's full Python regression, mirror parity, Android lifecycle tests, arm64 APK build and APK metadata checks all pass. Broad general-English comprehension, open-domain learning, cross-process concurrency, physical-device performance/endurance and independently supplied evaluator attestation remain unproven and are not claimed complete.



### G61–G72 implementation wave — CI qualification passed (2027-01-01)

- Merged into `main` by PR #4 at merge commit `fa6839ff02d8ff0834c1381cc7b4dba5a4fa124a`.
- Qualification workflow run `53138935186` completed successfully on the final PR head `d3581519c7b6003fa959e08a7bcd44a00c4a73db`.
- Full Python regression: **599 passed**.
- Root-to-Android source/test mirror verification: **266 files checked, exact byte-for-byte parity**.
- Android lifecycle unit tests: passed.
- Android debug APK: built successfully; package `com.gaifia.mobile.debug`, ABI `arm64-v8a`, metadata verification passed.
- APK SHA-256: `a9dad1bfd53b544e375a995e52c492a2d933b8030d55c25a0a26da13371c7974`.
- The phone correction bridge now uses a stable single-user provenance identity; repeated corrections from one phone user cannot masquerade as three independent sources. A regression test covers this.
- This establishes code/CI qualification for the implemented bounded stack; it does not establish real-world intelligence, broad English comprehension, open-domain mastery, or general-purpose transfer.

### Remaining external acceptance gates

Run 2's implementation and CI qualification wave is merged, but the overall blueprint is **not fully certified** until these evidence-dependent gates are met:

1. Independent evaluator: a genuinely independent evaluator must supply a valid Ed25519 attestation for the exact candidate/evaluator/benchmark digests. The project must not self-sign this.
2. Target device: measure peak RSS, CPU, storage, latency, battery/endurance, cancellation/restart recovery and concurrent workload behavior on a representative Android phone. CI APK compilation is not device qualification.
3. Concurrency boundary: G71 currently serializes transactions within one process using a re-entrant lock; cross-process locking and crash/power-loss stress remain unverified.
4. Capability scope: G61–G72 add bounded controlled-language/discourse, typed inquiry, explicit correction learning, narrow preference learning, and tested symbolic transfer. They do not prove broad natural-language comprehension, open-domain autonomous learning, or general cross-domain mastery.
5. Training evidence: staged D0–D5 orchestration is implemented and tested, but a full, provenance-audited training run with real provider-streamed datasets and held-out capability evaluation has not been completed or claimed here.
6. Release signing: the verified APK is debug-signed. Production update continuity still requires the owner's stable private signing key and a production release build.

The external-AI teacher/dataset-curation workflow remains excluded as instructed. No pretrained model weights, MoE, Mamba, or external LLM core were introduced.


### Run 2 second-four-gap implementation wave (G73–G76; qualification pending)

- G73 adds HMAC-SHA256 evaluator attestations bound to evaluator identity/version, report digest, sealed split digest, nonce and expiry. Verification rejects changed reports/splits, wrong keys, expired attestations and version mismatch. The secret is caller-managed and is not included in the attestation. This authenticates possession of the shared secret; it does not establish independent evaluator identity unless the secret is provisioned out-of-band and protected.
- G74 adds a protected operation-kernel policy façade: operations must be explicitly registered; effectful operations require a user-confirmed, task-bound, expiring permission grant; oversized inputs and unregistered operations are rejected; an append-only in-memory audit chain is hash-verifiable. This is an enforcement façade for callers that route execution through it, not an OS sandbox and not yet wired into every Android action path.
- G75 adds bounded validation for untrusted JSON-like payloads, enforcing total bytes, nesting depth, node count and string limits; it rejects cycles, non-finite values, unsupported objects and credential-like fields before ingestion. This is parser-side resource hardening, not complete provider or process isolation.
- G76 adds an offline checkpoint qualification path: import verified cognitive state, derive typed bindings, synthesize a plan only from an explicitly registered local operation registry, execute it under a resource budget and report the output/trace digests. It has no provider client or downloaded model path; a missing plan is reported rather than fabricated.
- Added focused regression tests for G69–G76 and mirrored every new source/test file byte-for-byte into Android's Chaquopy and asset trees. G71's process-local RLock prevents lost updates among concurrent threads, but does not provide cross-process locking.
- Updated the Run 2 qualification workflow to run the G0–G76 regression and avoid cancelling an active qualification run. The latest full regression, Android lifecycle tests, arm64 APK build and APK metadata verification have not yet been observed for this branch; all new functionality remains unqualified until that workflow completes successfully.

These additions close implementation slices for contextual language, correction learning, in-process memory contention, evaluator report authentication, protected operation policy, payload bounds and offline checkpoint execution. They do not close broad general-English comprehension, broad-domain developmental learning, independent external evaluator provisioning, end-to-end Android enforcement of the protected kernel, cross-process concurrency, or real-device performance/endurance. No general intelligence or full Run 2 completion claim is made.


### Training expansion Batch 1 — provider curriculum integrity (G77–G80; implementation pushed, qualification pending)

- G77 adds a provider-card contract bound to dataset identity, full immutable revision, licence and access state. Gated/private datasets fail closed pending a separate access review.
- G78 adds an explicit review record bound to the exact dataset revision and provider licence. Rights, safety, privacy, benchmark-contamination and quality approvals are all required. The current Android bridge records explicit device-owner confirmation; it is not a cryptographically authenticated reviewer identity.
- G79 adds strict schemas for the six currently registered task types (arithmetic, n-ary integer expressions, relational chain/branching, controlled-language constructions and static Python structure). Unknown or free-form rows are rejected rather than silently treated as learnable.
- G80 requires stable example IDs and source-family group IDs, preserves source locators, rejects duplicates and row-level risk flags, and enforces row/byte budgets before G33 intake. Missing group IDs are rejected instead of synthesizing one group per row and accidentally defeating leakage-resistant splits.
- Wired the new intake gate into both Android Python copies. The root, Chaquopy and Android asset copies of the new provider module are byte-identical; the Android bridge changes are mirrored.
- This batch hardens intake, not capability breadth. Existing learners still accept only their registered task schemas. Raw GSM8K/MBPP/general text rows are not automatically converted into competence; source-specific, answer-verified adapters and broader domain learners remain future work.
- Tests were added for revision-bound review, licence/access rejection, task-schema validation, missing group IDs, duplicates, risk flags and byte limits. Qualification is pending; no test pass or device launch is claimed until CI runs.


### Training expansion Batch 1 — data-to-curriculum foundation (G81–G83; implementation pushed, qualification pending)

- G81 adds source-specific bounded adapters for GSM8K and MBPP raw rows. GSM8K conversion accepts only explicit, arithmetically consistent final binary addition/multiplication equations; it does not infer operations from prose. MBPP conversion produces static Python AST-shape tasks from reference source without executing code. Both require an explicit source-family group ID and reject unsupported/malformed records.
- G82 connects revision-pinned Hugging Face streaming to provider metadata/review gates, source adapters and G77–G80 normalization. It processes bounded pages in memory, persists only the cursor checkpoint, preserves the provider offset, and does not download or persist the corpus.
- G83 adds the provider-to-D0–D5 orchestration boundary. It binds the staged manifest to the exact accepted intake digest, requires all six stage runners, delegates sequential held-out gate checks and transactional candidate promotion to G67, and refuses to launch if the curriculum builder or any stage is missing.
- Mirrored the new modules and focused source-adapter tests across root, Chaquopy Python and Android assets. Qualification workflow now triggers on the Batch 1 branch and includes the new regression test.
- Important limitation: G83 requires a curriculum builder that maps accepted typed rows into real learner-specific episodes and split manifests. It does not fabricate missing domain learners. The currently supported GSM8K/MBPP adapters are narrow and do not establish general language or programming competence.
- Implementation commits are pushed to the Batch 1 branch and included in PR #7. CI, complete mirror verification, Android build and device tests have not yet been run/verified for this updated head; do not mark the batch qualified yet.


### G84 — real GSM8K-to-G14 learner bridge (implementation pushed; qualification pending)

- Added a concrete bridge from G82/G77 typed arithmetic experiences into the existing G14 bounded expression-induction learner.
- Builds deterministic source-family-disjoint train, validation and test partitions without inspecting answers for split assignment; requires at least five independent groups and rejects duplicate IDs/input pairs.
- Learns only within G14's explicit integer expression grammar, rejects ambiguous/no-fit/incomplete induction, and reports held-out validation and test accuracy separately.
- Mirrored module and tests into root, Chaquopy Python and Android assets.
- Scope is intentionally narrow: this is a genuine arithmetic procedure-learning path, not natural-language comprehension or broad mathematical reasoning. MBPP remains a static syntax/AST structural task with no executable correctness learner. D0–D5 orchestration still requires registered, evidence-producing runners for every stage; no stage gate is fabricated or marked passed.
- G0–G83 qualification had passed both Python regression/mirror integrity and Android lifecycle/arm64 APK jobs on commit 876e936. G84 introduced a new qualification run; its result is pending.


## Authoritative 19-section blueprint coverage audit (2027-01-01)

This matrix accounts for every heading in the founder-approved 19-section blueprint. "Partial" means an implementation slice exists but the section's full acceptance criteria are not satisfied. A passing CI workflow qualifies only the code/tests it actually ran; it is not evidence of broad intelligence or target-device behaviour.

| # | Blueprint section | Repository evidence / current disposition | Status |
|---:|---|---|---|
| 1 | Mission, scope and non-goals | README, integrated architecture and this ledger encode the one-brain, CPU-first, no-pretrained/no-Transformer/no-MoE/no-Mamba/no-external-LLM-core constraints and capability non-claims. | Accounted for; guardrails must remain enforced |
| 2 | Core architectural principle | Shared provenance-aware state, one coordinator, one learning lifecycle, modular-monolith-first and proposal-only workers are present in the architecture and runtime contracts. | Partial integration |
| 3 | Autonomous agent and built-in specialist architecture | Sequential proposal-only worker/coordinator infrastructure exists; native plans are synthesized for registered supported task families. Broad autonomous task interpretation, plan invention, specialist coverage, cancellation/isolation and full task loop remain incomplete. | Partial |
| 4 | Integrated cognitive architecture | G34-G40, DACS and UnifiedCognitiveRuntime connect typed intent, workspace, inference, planning, memory and operations. Raw-language-to-grounded-cognition integration and end-to-end autonomous control remain incomplete. | Partial |
| 5 | Reasoning foundation — P0 | Typed symbolic substrate, bounded Horn/Datalog-style inference, incremental evaluation, rule induction, contradiction handling and evidence traces have regression coverage. Coverage remains bounded by implemented grammars and task families. | Implemented bounded foundation; broader reasoning open |
| 6 | Unified learning mechanism | Shared procedure lifecycle, guided corrections, preference learning, replay, provider intake and GSM8K-to-G14 arithmetic learning exist. Full D0-D5 lifecycle with genuine stage runners and domain learners is not complete (G85 remains open). | Partial; critical gap |
| 7 | Memory and concept development | One persistent store with working, episodic, semantic, procedural, meta-procedural and lexical views; provenance, dependencies, invalidation/recomputation and consolidation components exist. Cross-process/power-loss consistency and complete view lifecycle qualification remain open. | Partial |
| 8 | Discovery, inquiry and self-improvement | Active inquiry, source reliability diagnostics, hypothesis comparison, bounded representation construction, counterexamples and correction/relearning slices exist. Autonomous open-ended discovery and safe self-improvement across domains are not established. | Partial |
| 9 | Demand-Activated Cognitive Subsystems (DACS) | Metadata catalogue, dependency-aware activation, cold/warm/hot residency, integrity checks, bounded streaming and task-scoped release are implemented and mirrored. End-to-end activation of every resource family and phone-scale memory/latency/eviction qualification remain. | Engine implemented; integration/measurement partial |
| 10 | Programming first-class competence | MBPP source adapter yields static Python AST-shape tasks only. No executable program-correctness learner, robust code synthesis/debugging, sandboxed execution curriculum or broad programming competence is established. | Not complete |
| 11 | External learning sources / optional AI assistance | Governed Hugging Face metadata/revision/licence review, bounded remote streaming, typed adapters, user corrections and native learning paths exist. External AI teacher/dataset curation remains explicitly excluded; broader source adapters and domain learners remain. | Partial; AI-teacher workflow excluded |
| 12 | Resource-bounded training, infrastructure and portability | CPU-first launch profile, resource limits, digest-bound checkpoints, recovery, Android runtime and portable state paths exist. The present launch profile is only a three-episode synthetic arithmetic pilot; actual full developmental training and phone measurements remain. | Partial |
| 13 | Security, governance and reliability | Provenance/licence/safety/privacy/benchmark review, bounded payload validation, operation permission façade, audit evidence and single-writer recovery are present. Authenticated reviewer identity, kernel enforcement across every action, independent evaluator provisioning and cross-process/device stress remain. | Partial |
| 14 | Implementation roadmap and capability gates | G0-G86 and D0-D5 work are tracked in code, research reports, workflows and this ledger. G85 is explicitly outstanding; no stage may be marked passed without real evidence. | Accounted for; not all gates passed |
| 15 | Evaluation programme | Regression suites, held-out splits, sealed evaluation, benchmark runs, mirror checks and Android build checks exist. Real-world/provider-data capability evaluation, independent evaluator attestation and target-device endurance remain. | Partial |
| 16 | Initial development priorities | The implementation sequence is represented by the seven completion workstreams above and the G-series. UI/DACS foundations and substantial runtime/learning slices exist; the remaining acceptance work is listed below. | Tracked; not complete |
| 17 | Open design decisions | The integrated architecture and runtime contract retain unresolved questions on representation invention, semantic grounding, causal learning, memory consolidation, curriculum transfer and resource/capability trade-offs. | Explicitly open |
| 18 | Repository map and source documents | README, research specifications/reports, curriculum manifests, root Python, Chaquopy sources, Android assets and mirrored tests provide the source map. Branch/ledger drift is corrected by this audit; keep future changes mirrored and indexed. | Accounted for; maintenance required |
| 19 | Final architecture statement | The one-brain/shared-state/controller/learning-system architecture and all exclusions are recorded as governing invariants. The repository remains a bounded research implementation, not a claim of completed general intelligence. | Accounted for; implementation still partial |

### Current batch disposition and qualification

- Training Batch 1, G77-G84, is implemented on PR #7 and its qualification workflow passed: 632 Python tests, root/Android mirror checks, Android lifecycle tests and arm64 APK qualification. G84 is therefore not pending; its arithmetic learner bridge is narrowly qualified.
- Training Batch 2A is implemented on PR #9: OS-backed single-writer durable recovery. It is based on the Batch 1 branch.
- Training Batch 2B is implemented on PR #10: Android persisted status and checkpoint-safe controls, process-death restoration, and the versioned CPU-first launch profile. Final-head workflow run 53149400593 completed successfully: Python regression/mirror job and Android arm64/lifecycle job both succeeded. PR #10's reported qualified regression is 635 tests; APK qualification was on the qualified implementation revision.
- PRs #7, #9 and #10 remain open and unmerged. PR #8 is a parallel earlier Batch 2 proposal and is not the authoritative continuation of the #9 → #10 sequence; do not merge overlapping PR #8 blindly.
- G86 launch-profile/operational reproducibility is implemented in the Batch 2 work. It only launches the bounded synthetic arithmetic pilot; it does not mean broad D0-D5 training is ready.
- G85 remains the principal unimplemented blueprint/training integration gap: genuine learner-backed curriculum construction and execution across all D0-D5 stages, with registered domain learners, real stage runners, held-out evidence, transactional promotion, continual replay/consolidation, rollback and stage reports. Missing domain learners must not be replaced with fabricated or synthetic pass results.

### Remaining blueprint acceptance work — do not mark complete

1. Complete G85: connect approved provider-streamed curriculum records to real learner-specific episodes and execute D0-D5 end to end. Add only genuine, schema-backed domain learners; programming currently has AST-shape intake but no executable correctness learner.
2. Complete native autonomy for the supported task surface: interpretation → inquiry → resource activation → plan → authorized execution → evidence evaluation → memory revision/consolidation → response/abstention, without host-supplied plan factories for the declared supported tasks.
3. Finish DACS integration for all blueprint resource classes and prove eviction/reload without loss of durable learned state.
4. Finish cross-view memory lifecycle and qualify contradiction/retraction/recomputation/consolidation/rollback across process restart and concurrent writers, including cross-process and power-loss behaviour.
5. Expand language, preference/judgement, programming and other domain learners only with declared schemas, provenance, independent splits, held-out transfer and anti-forgetting evidence. Do not overstate current controlled-language or arithmetic results.
6. Close governance/security integration gaps: authenticated review identity, protected-kernel routing for every effectful action, external independent evaluator attestation and full audit coverage.
7. Perform representative physical Android-device qualification: peak RSS, CPU, storage, latency, battery/thermal endurance, page/resource eviction, cancellation, process death, restart, concurrency and offline operation.
8. Complete production release signing/update continuity with the owner's stable private signing key; debug APK success is not a production release.
9. Run one final integrated qualification from the authoritative merged candidate: complete Python regression, exact root/Chaquopy/assets/test parity, Android lifecycle tests, arm64 APK metadata checks, and evidence-backed D0-D5 evaluation.

The blueprint is fully enumerated but remains **open** until the acceptance work above is implemented and evidenced. Do not begin post-blueprint work as part of this completion run.

### Outside-blueprint boundary — founder-confirmed

The only outside-blueprint topic the founder has identified is the parameter/capacity design discussed under advanced methods of Option 3: GADM, with a proposed initial target of 350M capacity units (CCU, not neural-network weights), dynamic allocation, evidence-based expansion, continuous meaningful adjustment without an arbitrary lifetime adjustment cap, and consolidation/compression/recycling before expansion. This is recorded as a separate future topic only; it is not a blueprint completion item and must not be implemented during this blueprint-closeout task.

Founder-approved post-blueprint scope clarification (2027-01-01): Gaifia must itself develop audio-to-text capability (speech/audio recognition and transcription) and video-to-text capability (including speech transcripts, subtitles/captions and visible-text extraction). This is a future workstream to begin only after the existing blueprint closeout; it is not permission to skip or replace current blueprint acceptance work. Chromium may provide optional extraction tools, but Gaifia must develop and evaluate its own extraction competence. Chromium is not a source of training examples. Training examples must come from governed provider-hosted datasets with paired audio/transcripts and video/transcripts/subtitle/visible-text annotations, with provenance, licence/safety review, independent splits and held-out evaluation. Stream/cache records rather than downloading giant corpora where possible. TTS remains excluded. Do not start this workstream during the current blueprint-closeout run.

External-AI teacher/dataset curation remains excluded as previously instructed.


### G87 — native local-first cognitive memory (implementation pushed; qualification pending)

- Added `NativeCognitiveMemory` backed directly by Gaifia's own persistent cognitive store. Learn, retain, recall, unlearn and relearn work locally without an external database, vector service or RAG dependency.
- Recall uses bounded direct retrieval over active native memory records; retraction removes records from active recall while preserving audit history; relearning creates a versioned replacement and invalidates dependent records through the shared memory service.
- Added regression tests for process-restart recall, direct local memory, unlearning, corrected relearning, dependent invalidation and scan budgets. UnifiedCognitiveRuntime now exposes remember/recall/unlearn/relearn and injects relevant local recalls as typed memory context into supported task operations.
- Mirrored source and tests across root, Android Python and Android assets. Qualification run `53153629813` passed complete Python regression, byte-for-byte mirror integrity, Android lifecycle tests and arm64 APK build/package verification. Physical target-device performance, broad retrieval quality and endurance qualification remain pending.


## Post-blueprint research queue — 2027-01-01

- **Adaptive Cognitive Plasticity (ACP):** research proposal for Gaifia-native associative, homeostatic, inhibitory, eligibility-trace, three-factor, structural and metaplastic regulation over the existing shared cognitive state. This ports principles, not NOESIS architecture or a biological-neuron implementation.
- **Lossless compact-state packaging:** investigate canonicalization, deduplication, graph factorization, dictionary/entropy coding, exact delta encoding and selective lazy residency as the safe interpretation of a compact container with selectively expandable contents. Preserve provenance, dependencies and exact reconstruction.
- **Quantization policy:** no default lossy quantization. Any lower-precision auxiliary-weight representation is opt-in and must pass frozen behavioural, transfer, calibration, robustness, safety and regression gates against an exact reference. If fidelity cannot be demonstrated, retain exact weights.
- **Auxiliary Neural Substrate (ANS):** optional lightweight neural weights may support narrow tasks but must never become Gaifia's core intelligence, memory authority or reasoning substrate. Native cognition must remain functional with ANS disabled.
- These are proposals, not implemented capabilities or current blueprint acceptance items. See `research/ADAPTIVE_COGNITIVE_PLASTICITY_AND_COMPACT_STATE.md`. Keep them deferred until blueprint closeout.

## Post-blueprint capability programme — native Mythos-like capability targets

The founder's target is to develop selected frontier-level capabilities associated with Mythos **through Gaifia's own cognitive architecture**. This is capability reproduction, not copying Mythos, its weights, its implementation, or another frontier model. These targets are a distinct post-blueprint programme and must not be treated as already implemented or as grounds to skip blueprint closeout.

Capability targets to map into G61 onward, with explicit cognitive mechanisms, measurable milestones, and progressively harder qualification experiments:

- Autonomous software engineering: understand repositories and tasks, plan changes, edit code, run tests, diagnose failures, revise and verify results.
- Deep research and scientific discovery: formulate questions and hypotheses, gather and assess evidence, design discriminating experiments, reason over results and preserve provenance.
- Long-horizon autonomous work: decompose goals, schedule and resume work, maintain state/checkpoints, manage dependencies and recover from interruptions.
- Advanced reasoning, problem-solving and transfer: solve difficult multi-step problems, compose learned procedures, detect limits and demonstrate transfer to held-out tasks.
- Defensive cybersecurity in controlled environments: reason about vulnerabilities, inspect and test authorized targets, validate findings and operate within strict permission boundaries.
- Controlled computer and tool operation: learn tool affordances, select and sequence actions, validate tool outputs, handle errors and require authorization for consequential actions.
- Self-evaluation and adaptation: detect uncertainty and errors, evaluate outcomes, learn from failures, revise strategies and measure improvement without self-authorizing changes to protected controls.
- Integrated autonomous agency: native inquiry, planning, memory, research-method learning, learned tool use, identity/personality continuity, safeguards and controlled self-development operating through one shared cognitive architecture.

These capabilities must emerge from Gaifia's shared controller, cognitive state, learning/consolidation lifecycle, protected execution, validation, provenance, resource governance, checkpoints and rollback. Do not implement them as separate brains or use MoE/Mamba. External AI must not become a required operational core; external-AI teacher/data curation remains excluded unless the founder separately changes that constraint.

Each capability needs a mechanism map, staged implementation, measurable acceptance criteria, adversarial and failure tests, held-out transfer tests, and resource-bounded qualification. Do not claim parity with Mythos or frontier systems without direct, reproducible evidence.

Reference: `research/MYTHOS_CAPABILITY_REPRODUCTION_ROADMAP.md`.

## Additional post-blueprint research — autonomous training and architecture lifecycle (2027-01-01)

The founder has directed that the newly identified training automation and transferable model-lifecycle research be documented. The following specifications are now recorded:

- `research/AUTONOMOUS_TRAINING_LIFECYCLE_AND_ORCHESTRATION.md`: unattended campaign state machine; conventional pretraining/SFT/preference-alignment stages mapped to Gaifia-native developmental learning; honest loss-versus-native-metric reporting; automatic bounded parameter tuning with canary evaluation and rollback; mandatory 40-minute training / 20-minute rest cadence; timezone-aware daily scheduling windows; atomic checkpoints; interruption/recovery/replay; stage gates and production qualification.
- `research/MODEL_ARCHITECTURE_TRAINING_LIFECYCLES_AND_TRANSFER.md`: Transformer lifecycle as a reference only, plus CNN, RNN/LSTM/GRU, encoder-decoder, GNN, diffusion, JEPA, reinforcement learning, evolutionary optimization, reservoir, associative/memory-based, neuro-symbolic and continual-learning lifecycles. It identifies transferable data, evaluation, optimization, reliability and deployment practices without changing Gaifia's core architecture.
- `research/MYTHOS_CAPABILITY_REPRODUCTION_ROADMAP.md`: native capability development milestones G61+ and their qualification approach.

### Training automation constraints

- Once the owner starts a preflight-approved campaign, ordinary stage progression, monitoring, parameter adjustment, checkpointing, recovery and gate decisions are intended to run without routine user intervention.
- The 40/20 cadence is campaign-wide and cannot be bypassed by parallel learners. Thermal/resource safeguards may extend rest or pause; they cannot shorten mandatory rest.
- Training is permitted only inside configured timezone-aware daily windows. At window closure, the system checkpoints at a safe boundary; rest time continues in real time; the next training burst waits until both the rest deadline and an allowed window are active.
- Differentiable auxiliary learners may report real training/validation losses and gradient diagnostics. Gaifia-native non-gradient learners must report objective-specific acquisition, held-out transfer, calibration, retention, correction, anti-forgetting and resource metrics; no synthetic scalar loss may be invented.
- The pipeline may use SFT/RLHF/DPO lifecycle concepts as references, but Gaifia must not adopt a Transformer objective or require external AI teachers/raters. Native preference learning is conditional on genuine preference data and held-out evaluation.
- No production-ready claim is allowed until the exact release candidate passes functional, sealed-evaluation, safety/security, recovery, offline, packaging and representative-device resource gates.

These documents are specifications, not implementation evidence. They do not establish that the unattended pipeline, automatic tuning, 40/20 scheduler, arbitrary daily-window scheduler or production qualification is already implemented.

### Blueprint status reconciliation

The founder believes the authoritative Gaifia blueprint PDF requirements are now covered without stubs and has directed work to proceed to the newly documented post-blueprint programme. The last repository evidence in this ledger still lists specific blueprint acceptance items as open, including G85/D0-D5 genuine learner integration, independent evaluator attestation, broad held-out developmental evidence, complete lifecycle/recovery qualification and physical Android qualification. Therefore, this ledger does not silently mark those items complete: the owner's direction to proceed with research documentation is recorded, while formal blueprint closure remains evidence-dependent and must be reconciled against the exact final implementation/test results before any production-readiness claim.


### Evaluation reference expansion

The architecture-lifecycle document now also enumerates conventional Transformer training-time diagnostics and test families for pretraining, SFT, preference optimization/RLHF, safety, tool use and pre-release qualification, plus architecture-specific evaluation patterns for CNN, recurrent, encoder-decoder, graph, diffusion, reinforcement-learning, evolutionary, continual and associative/memory systems. These remain comparative test-design references. Gaifia must use native metrics where conventional loss/perplexity is undefined; benchmark scores cannot be substituted for capability evidence.

## G86 — autonomous training campaign orchestration (implementation in progress)

- Added `gaifia/autonomous_training.py` and byte-identical Android Chaquopy/assets mirrors, plus mirrored regression tests.
- Implemented timezone-aware recurring/overnight windows, fixed 40-minute active / 20-minute rest cadence, restart-persistent phase state, atomic digest-verified campaign checkpointing, separate training/evaluation/operations telemetry, bounded single-parameter canary tuning, typed G55 gate-evidence checks, retry limits, and fail-safe production-qualification callback.
- Failed stage candidates are quarantined and are not promoted into the committed candidate state.
- This is an orchestration kernel, not a complete integration with every D0–D5 learner, the Android foreground service, or the final production evaluator. The production qualifier remains an injected contract and must be connected to the full release qualification suite. G85 D0 calibration, independent held-out acquisition, and compositional-transfer blockers remain open.
- Qualification is pending the complete Python regression, Android lifecycle/build, and exact mirror-integrity workflow. Do not mark autonomous full training or production readiness complete until those checks and real learner/evaluator integration pass.

### Thermal cadence correction and implementation (2027-01-01)

The founder confirmed the exact operating policy:
- Normal: 40 minutes active training, then 20 minutes rest.
- Thermal throttling: checkpoint at the current bounded episode boundary, suspend for 25 minutes, then resume the same stage and saved in-stage progress.
- After the first thermal recovery, remain in thermal mode: 45 minutes active training, then 20 minutes rest, repeating until another thermal event triggers another 25-minute recovery.
- Training-window closure remains a separate safe checkpoint/pause condition; it must not discard stage progress.

Implemented on branch `autonomous-training-lifecycle`:
- G86 `CampaignPolicy` now fixes the thermal values at 25/45/20, persists thermal mode/event count/recovery deadline, and selects 40/20 or 45/20 cadence.
- `notify_thermal_throttle` records the event and recovery deadline without discarding the saved stage-progress cursor.
- `StageOutcome.progress_state` persists in-progress stage state after each bounded runner quantum; the next quantum receives it under `__gaifia_stage_progress__`. A passing gate clears that cursor only after promotion.
- Root, Android Python and Android asset copies of the G86 controller were synchronized.
- Added regression cases for the 25-minute recovery boundary, 45/20 repetition, restart persistence, and rejection of shortened thermal intervals.
- Android `TrainingService` now uses Android thermal status MODERATE-or-higher as a throttle signal, persists cadence timers across process death, checkpoints at bounded episode boundaries, releases its partial wake lock during rest, and resumes after the 25-minute or 20-minute deadline. It remains in 45/20 mode after recovery.

Not yet verified:
- These latest thermal changes have not yet run through GitHub CI or a physical Android device; no passing result is claimed.
- The G86 campaign coordinator is still not connected end-to-end to the Android foreground service. The Android service currently advances the existing phone curriculum/dataset session, not the complete D0-D5 autonomous campaign.
- The D0-D5 stage-runner implementations, full campaign wiring, in-window scheduler integration on Android, and exact full-stage resume across every interruption remain open. The saved G86 stage-progress contract is implemented, but no complete stage runner currently proves its use.
- The thermal detector uses Android API 29+ thermal status; devices/API levels without that signal need an explicit unsupported/unknown state rather than an invented thermal reading.

This correction implements the agreed cadence policy in the controller and Android service, but it does not close the autonomous training programme or the remaining blueprint.

### Training process locking and launch checkpoint integration (2027-01-01)

- Added `gaifia.training_run_control`: an exclusive local process lock with dead-owner recovery and owner-token-safe release, plus atomic, digest-verified, manifest-bound, monotonic run checkpoints.
- Integrated the lock and run checkpoint into the desktop/CPU `training_launch.run_launch` path. A run now serializes writers, rejects changed manifests/revisions/profile pins, and persists the episode cursor and stage/status summary.
- Mirrored the module and launcher into the Android Python runtime and assets; added root and Android asset regression tests.
- The Android foreground service now acquires the same lock in its app-private state directory before starting a training session and releases it in `finally`; a process-death stale lock is recoverable.
- Updated the CPU-first pilot profile's runtime declaration to Python 3.11 and listed the new run checkpoint.

Qualification boundary: these are local-filesystem locks, not distributed locks across separate devices or unrelated state directories. The new changes have not yet been run through CI or on-device tests. The launcher remains a bounded synthetic arithmetic pilot. This does not integrate the G67 D0-D5 staged orchestrator with Android, nor supply missing stage learners/data/evaluators.

### G67 bounded stage-quantum resume integration (2027-01-01)

- Extended `StageContext` with immutable `progress_state`, loaded from the durable staged-training journal.
- Extended `StageRunResult` with an explicit completion flag and immutable progress payload.
- An incomplete runner quantum must return NOT_RUN/BLOCKED gate evidence and a progress cursor. The orchestrator checkpoints that cursor, leaves the stage uncommitted, and returns paused.
- On resume, the same stage receives the exact persisted cursor. Only a completed result with passing typed gate evidence can be committed; promotion clears the stage cursor.
- Added a regression test that interrupts a stage at episode 42 / dataset row 900, resumes the same stage with that cursor, and verifies that no candidate is committed before its gate passes.
- Mirrored G67 into both Android Python trees and mirrored its test into Android assets.

This closes the generic G67 in-stage cursor contract. It does **not** claim that the concrete D0-D5 learners already emit these partial results or that Android invokes G67; those integrations remain separate unfinished work.


### G85-to-G67 D0 adapter implementation (2027-01-01)
- Added `gaifia/g67_d0_adapter.py` and Android Python/assets mirrors. It binds a real G85 foundational-stage callback to G67's typed stage-runner contract, verifies the frozen split digest and D0 stage identity, and passes through only G85's genuine gate evidence.
- The adapter explicitly refuses to offer G85's isolated temporary candidate snapshot for promotion, even if a future report incorrectly marks it promotion-ready. A durable candidate-state handoff is still required.
- Added root and Android asset tests for blocked-evidence passthrough, split mismatch, stage mismatch and isolated-candidate rejection.
- G67's new resumable progress fields also had a missing `dataclasses.field` import; corrected in root and both Android mirrors.
- No GitHub Actions run was returned for the latest direct-push commits. These changes are committed but not CI-verified. D1-D5 still lack a complete real runner registry; no full D0-D5 training launch is claimed.


### G67 concrete D1-D5 runner adapters — 2027-01-01
- Added `gaifia/g67_d1_d2_adapters.py` (root and Android mirrors). D1 adapter invokes G60 guided-training callback and the actual G61 held-out dialogue evaluator; D2 invokes G63 human-preference ranker training and held-out evaluation; D3 invokes G64 hard-gated post-training evaluation; D4 invokes G65 new-skill/replay evaluation with rollback and resource checks; D5 accepts only typed sealed cross-domain qualification evidence. Every stage requires an explicit workload/snapshot callback; no fake dataset, default pass, or auto-generated evaluator exists.
- Added `assemble_d0_d5_runner_registry`, which requires six explicit callbacks and returns the exact G67 stage mapping. D0 is still supplied through the separate G85 adapter.
- Added root and Android asset tests for D5 evidence handling and complete registry requirements.
- These are execution adapters, not a ready-made complete training campaign: reviewed workload providers, durable candidate-state snapshots, real modality-specific datasets and actual D5 evaluator still must be supplied. G68 independent human Ed25519 release attestation remains a separate release gate.


### D3 metric correctness correction (2027-01-02)
- Corrected G64's `abstention_calibration`: it now measures whether the runtime correctly chose to act or abstain, independently of whether the selected candidate was the correct candidate.
- Previously, a wrong candidate selection incorrectly counted as an abstention-calibration failure even though the runtime correctly chose to act. Task success continues to measure exact candidate correctness.
- Added a regression where the selected candidate is wrong but the act/abstain decision is correct; task success drops while abstention calibration remains 1.0.
- Mirrored the runtime correction to Android Python and assets; mirrored the regression into the Android asset test bundle.
- This fixes a measurement defect only. It does not establish D3 qualification or close the D0-D5 learner integration.


### D0-D5 stage prerequisite enforcement (2027-01-02)
- Hardened the concrete G67 stage adapters so each stage checks its required prior gate before invoking workload providers or learner callbacks: D1 requires passed D0; D2 requires passed D0 and D1; D3 requires passed D2 and binds its policy to that exact committed D2 report; D4 requires passed D3; D5 requires passed D4.
- This closes a bypass in which direct invocation of a stage adapter could start loading or processing later-stage workloads with only a present-but-blocked prior gate. G67's coordinator checks remain in place; adapters now defend their own boundary too.
- Added regression tests proving blocked prior evidence prevents the D1, D2, D3, D4 and D5 workload callbacks from running. Runtime and tests are mirrored to Android Python/assets.
- The new tests have not yet been confirmed by a completed CI run. No D0-D5 campaign is claimed to be executable end-to-end; real workload providers, durable candidate-state handoff and D0 independent evaluation gaps remain.


### Durable D0 candidate-state handoff (2027-01-02)
- G85 can now write its isolated candidate cognitive snapshot to an explicitly supplied, new quarantine path. Existing files are never overwritten; the candidate remains separate from the live store.
- The report includes the durable snapshot locator and a digest of the exact persisted snapshot. G85 verifies the on-disk bytes still match the evaluated candidate before returning.
- The G67 D0 adapter verifies the file exists, checks the outer snapshot digest, opens it through `PersistentCognitiveStore` to validate the snapshot envelope/record digest/dependencies, and rejects promotion-ready reports unless the candidate is durable, the D0 gate passed and no blockers remain.
- Default G85 operation remains temporary and isolated. No existing live memory is modified by D0 acquisition. The durable handoff is an enabling boundary, not evidence that the D0 calibration/transfer/held-out acquisition blockers have been solved.
- Added tests for durable quarantine persistence, overwrite refusal, adapter digest validation and tamper rejection; mirrored G85/G67 modules and tests to Android Python/assets. CI qualification remains pending.


### Atomic D0 candidate promotion boundary (2027-01-02)
- Added `PersistentCognitiveStore.compare_and_swap_snapshot`: it validates a candidate snapshot and atomically replaces the authoritative store only when the current store's snapshot digest still matches the frozen parent digest. Concurrent memory updates therefore reject stale candidate promotion without overwriting newer knowledge.
- Added `commit_d0_candidate_snapshot` as the G67 D0 commit callback primitive. It requires a typed promotion-ready report, a passed D0 gate, no blockers, a durable candidate file, matching content digest and a valid persistent-store snapshot envelope; then it performs the parent-digest compare-and-swap and verifies the promoted digest.
- Added tests for successful candidate promotion and rejection after a concurrent parent-state change, plus store-level CAS tests. Android runtime/assets and test assets are mirrored.
- This supplies the atomic D0 candidate handoff primitive. It does not yet create a complete Android D0-D5 workload registry or solve G85's independent calibration, compositional-transfer and held-out-acquisition evidence blockers.


### Qualification feedback for stage-boundary hardening (2027-01-02)
- The first CI run after D0-D5 prerequisite enforcement verified all 343 root/Android source and test files were byte-identical, then reported **782 passed, 2 failed**. Both failures were legacy D5 adapter tests that constructed a stage context without the now-required prior D4 evidence; the adapter correctly rejected that incomplete context before invoking its evaluator.
- Updated those test fixtures to supply a passed D4 gate, preserving the new fail-closed runtime behavior. A fresh qualification run is pending; no pass is claimed yet.


### D0 promotion provenance binding (2027-01-02)
- Tightened the D0 promotion helper: the typed acquisition report must match the report's dataset ID, immutable version and split digest; the D0 gate evidence must bind to that same split; every learned task must have its active G58 source manifest and active procedure in the candidate snapshot, with matching source ID and revision.
- This prevents a valid-but-unrelated cognitive snapshot from being promoted merely because its file digest is correct. The candidate must contain the actual acquired procedure records tied to the reviewed source and frozen split.
- Added source-manifest/procedure-backed promotion fixtures and mirrored the updated adapter/tests. The next full regression is required before treating this promotion path as qualified.


### Latest regression evidence after D0/D1-D5 hardening (2027-01-02)
- Full root Python regression: **784 passed** on the latest qualification run.
- Root-to-Android source/test mirror integrity: **343 files passed byte-for-byte**.
- Android arm64 lifecycle unit tests passed; the installable arm64 APK build and package/ABI/checksum verification also passed in the same qualification run.
- This verifies the current Python implementation and mirror consistency only. It does not qualify physical-device behavior, close the G85 D0 evaluation blockers, provide real D1-D5 workload providers, or establish a full training launch.


### Completed CI qualification for D0-D5 hardening (2027-01-02)
- Workflow run `53275825227` completed successfully.
- Python regression: **784 passed**.
- Root/Android source and test mirror integrity: **343 files matched byte-for-byte**.
- Android lifecycle JVM tests: passed.
- Android arm64 APK: built successfully; package, ABI and checksum verification passed.
- This remains CI/build qualification only. Physical-device operation/endurance, the D0 independent calibration/transfer/held-out acquisition gates, actual D1-D5 workload provisioning and full campaign launch remain open.


### Requalification after final D0 provenance checks (2027-01-02)
- Latest workflow `53276070600` includes the source-manifest/procedure provenance checks and atomic D0 promotion tests.
- Python regression: **784 passed**; mirror integrity: **343 files matched byte-for-byte**.
- The Android arm64 job is currently running its SDK/build/lifecycle qualification on this same revision; no result is claimed until that job completes.


### Batch 2A durable recovery hardening (2027-01-02)
- `run_launch` now validates the manifest-bound outer checkpoint and the committed G27 session journal before invoking any learner. A corrupt checkpoint, malformed journal, or checkpoint cursor ahead of the committed journal blocks before cognitive state can advance.
- Replaced the O_EXCL/PID stale-lock cleanup with a kernel advisory `flock` held for the full run. The kernel releases ownership on process death; the lock inode is retained so concurrent processes cannot accidentally lock different inodes at the same path.
- G27 resume now checks that the journal cursor is within the frozen episode manifest, completed episode IDs exactly match the committed prefix, learned/not-learned/deferred outcomes partition those completed episodes, invalid outcomes are a subset of not-learned, and cumulative resource usage is valid.
- Added regressions for corrupt outer checkpoint preflight, a checkpoint ahead of the session journal, valid-digest but impossible journal cursors, inconsistent outcome categories, and actual process termination releasing the OS lock.
- Root Python and both Android runtime mirrors, plus Android test assets, have been synchronized byte-for-byte.
- Full CI requalification is required before declaring Batch 2A complete. This entry records implementation progress, not a verified pass or a full training launch.


### Batch 2A recovery hardening CI evidence (2027-01-02)
- Workflow `53282339579` completed successfully on commit `de73fafc8646e195a04f9cc120d8ddb2e989b20d`.
- Full Python regression: **817 passed**.
- Root/Android Python and test parity: **352 files matched byte-for-byte**.
- Android lifecycle JVM tests passed; arm64 APK build and package/ABI/checksum verification passed.
- This qualifies the Batch 2A recovery changes on that exact commit. It does not verify a physical phone, launch the full D0-D5 campaign, or qualify later commits made after this run.


### Original-blueprint continuation: D0 provenance, D1 candidate binding, identity and credentials (2027-01-02)
- G56 split manifests now pin the dataset domain. G58 rejects foundational tasks whose declared domain differs from the pinned source domain. G85 cross-domain transfer validates both source and target domains against their respective pinned dataset revisions; regression tests cover task-domain and target-domain mismatches.
- Added a concrete G60-to-G67 D1 training callback. It clones the committed D0 cognitive state, runs the real guided learner in isolation, requires every guided task to be acquired, and persists the exact candidate through the staged candidate vault. G61 held-out dialogue evaluation receives the exact candidate digest, so the workload can evaluate the candidate that was actually trained rather than the live parent or an unrelated snapshot.
- The 271-token ADUSC bootstrap is now installed as a persistent identity_self_model record in the shared semantic memory view. Installation is idempotent and provenance-hashed; the record remains explicitly untrained and ordinary forgetting/revision is blocked pending an approved seed migration. Android installs it before exposing the runtime.
- Android credential storage now has separate AES-256-GCM Android Keystore keys and ciphertext slots for Hugging Face and GitHub tokens. The dataset UI supports saving and clearing each credential independently; existing Hugging Face storage remains backward-compatible. App backup is disabled, and tokens are not placed in cognitive checkpoints.
- Qualification run 53282761771 passed on commit c299bde423f9e77b12e494846da700c90d44741f: 820 Python tests passed, root/Android mirror-integrity check passed, Android lifecycle tests passed, and the arm64 APK build plus package/ABI/checksum verification passed. APK SHA-256: c7b8ee0f0b3a272b427a98739aca9a0e00ecd6fd8b900270a53a03de2240443c.
- These are verified implementation increments, not completion of the first-phase blueprint. Remaining first-phase work still includes real reviewed D0-D5 workload provisioning and full Android campaign wiring, G85 qualification on non-fixture data, physical-device performance/endurance, broader autonomy/language/learning coverage, remaining governance/security acceptance, and final release qualification. No full developmental training launch is claimed.


### Inquiry and evidence-history memory view (2027-01-02)
- Added the missing `evidence_history` logical view required by the original integrated cognitive architecture. It indexes explicit source manifests, learning experiences and typed evidence/evaluation records over the same authoritative store; it does not create a separate database or duplicate state.
- The Android memory inspection API and Memory page now expose seven views, including inquiry/evidence history.
- Added bounded record-scan checks to individual memory-view inspection and the full consistency report, preventing those diagnostic paths from bypassing the configured scan budget.
- Added tests for seven-view membership, shared-store identity and scan-budget rejection. Root Python, Android Python/assets, phone inspection and Android UI have been synchronized.
- CI qualification is pending. This closes the missing view surface at code level only; the wider inquiry/evidence lifecycle and cross-view target-device qualification remain open.


### D0 parent-state provenance binding (2027-01-02)
- G85 reports now carry the exact parent cognitive-state digest through the G67 D0 runner boundary. The report must match the staged context before it can return candidate evidence.
- The D0 commit helper independently verifies that the report parent digest matches the coordinator's expected parent digest before evaluating or promoting the durable candidate. The existing store compare-and-swap remains the final concurrency guard.
- Added regression coverage that a candidate built from a different parent is rejected and leaves the live store unchanged. The D0 test fixtures now populate the complete report schema, including the parent digest.
- The `evidence_history` view now also indexes D5 `qualification_evidence`; a duplicate registry key that masked this membership was found by regression and removed. Qualification remains pending after these latest changes.


### Seven-view memory and D0 parent-binding CI qualification (2027-01-02)
- Workflow `53286725186` completed successfully on the current qualification revision.
- Full Python regression: **825 passed**. Root-to-Android source/test mirror integrity: **353 files matched byte-for-byte**.
- Android lifecycle JVM tests passed; the arm64 APK built successfully and package/ABI/checksum verification passed.
- This qualifies the seven-view memory inspection, bounded memory scans, D0 report-parent binding, and the added regression fixes on that revision. It is CI/build evidence only; no physical-device endurance or complete D0-D5 training launch is claimed.


### G72 autonomous inquiry integrated into the unified cognitive runtime (2027-01-02)
- Integrated the bounded G72 typed-inquiry loop into `UnifiedCognitiveRuntime` and its controlled-language `run_text` entry point. When a supported native plan lacks required typed inputs, an optional answer provider can answer the minimum missing questions one at a time; the runtime then rebuilds its native plan and executes only after the operation contract is satisfiable.
- The inquiry loop remains non-executing: it gathers and type-checks evidence, but the shared controller and operation runtime retain execution authority. Unsupported, invalid, declined and budget-exhausted inquiry states remain explicit and fail closed.
- Each asked question now creates a provenance-bound `inquiry_evidence` record in the shared evidence-history view. Accepted answer content is not duplicated into the history record; it stores a digest and provenance. Unresolved questions remain in the persistent task workspace, and resolved questions are cleared.
- Added runtime regressions for accepted typed inquiry followed by native execution, wrong-type rejection, and persisted inquiry evidence. Root and Android runtime/assets/tests are byte-identical.
- Workflow `53287292425` passed: **827 Python tests**, **353 source/test mirror matches**, Android lifecycle JVM tests passed, arm64 APK build passed, and package/ABI/checksum verification passed. APK SHA-256: `3847a564650a3297d35ee4580dc6abca65bf52a8c840a6b968cc262798b12e48`.
- This qualifies the integrated typed-inquiry path on CI. It does not establish broad natural-language understanding, autonomous scientific discovery, or physical-device qualification.


### G67 write-ahead candidate promotion and interrupted-commit recovery (2027-01-02)
- The staged-training journal now writes a digest-bound `pending_commit` record before calling the stage promotion callback. It includes stage identity, parent/candidate digests, stage-manifest digest and typed passing gate evidence.
- On explicit resume, the orchestrator validates that pending intent against the frozen manifest and current journal cursor, retries the commit before invoking the stage runner, and advances the journal only after the commit callback confirms the exact candidate digest.
- G67's candidate vault commit is now idempotent when the authoritative store already contains the exact quarantined candidate. The D0 promotion helper has the same retry behavior, and the D0 binding retains its typed report after commit so a same-process journal retry can reconcile.
- Added regressions simulating interruption after candidate promotion but before journal commit; the resumed campaign commits the pending candidate without repeating the learner. Added idempotent retry tests for the candidate vault and D0 promotion.
- Workflow `53288225148` passed: **831 Python tests**, **353 root/Android mirror matches**, Android lifecycle JVM tests passed, and arm64 APK build plus package/ABI/checksum verification passed. APK SHA-256: `e6e0a33776e659995a4096587043099b44163ccc280b138506b69a5a0168e1ee`.
- Remaining recovery gap: the G85 typed D0 report is still held in the D0 campaign binding's process memory; a process restart between D0 execution and journal completion still needs durable report serialization/reload. No full D0-D5 launch is claimed.


### Blueprint closeout qualification — DACS, memory durability and device telemetry (2027-01-02)

- Added a DACS eviction/cold-reload regression proving that learned native memory remains durable and recallable after the task-scoped resident resource is released and reloaded.
- Added persistent-store fault-injection tests for pre-commit file-fsync failure and atomic-replace failure; both must preserve the previous valid snapshot and clean up temporary files.
- G67 now records a write-ahead pending-commit intent before candidate promotion and recovers that intent without repeating the learner stage. D0 candidate promotion is idempotent when the already-promoted candidate is encountered during recovery.
- Android training now samples process PSS/private-dirty memory, CPU time, available system memory, battery and thermal status; verifies bound memory/session checkpoint digests against the durable files; records thermal recovery/rest durations; and persists resource samples plus per-run qualification history. The report also records available device storage and the training-state footprint.
- Device qualification is deliberately fail-closed: a short CI/test run cannot pass the physical endurance gate. Default qualification requires at least six hours, 100 samples, memory limits, verified checkpoints, completed training and a safe thermal envelope.
- CI run `53288225148` passed on commit `8515d96f414be06d58c5e7305473abf0066dd143`: **831 Python tests passed**, **353 source/test files matched byte-for-byte** across Android mirrors, Android lifecycle tests passed, and the arm64 APK built with package/ABI/checksum verification.
- This is implementation and CI evidence only. No representative-phone endurance run, D0-D5 campaign, external evaluator attestation or production-signed release is claimed. The blueprint remains open.


### D0 durable-report restart recovery CI qualification (2027-01-02)

- G85 D0 reports now have a canonical, typed, integrity-bound serialization format. The G67 D0 binding persists the complete report atomically before returning candidate evidence and reloads it on campaign resume rather than rerunning acquisition.
- Enum values are serialized canonically; typed reconstruction rejects malformed, non-canonical or tampered report payloads. The report path is idempotent for identical evidence and refuses to overwrite different evidence.
- D0 promotion recovery now has a durable report source across process restarts, closing the earlier in-memory-only typed-report recovery gap.
- Workflow `53288872714` passed on commit `d91053e4ee5f32d0cfae573625a36221b06b1100`: **832 Python tests passed**, **353 source/test files matched byte-for-byte** across Android mirrors, Android lifecycle JVM tests passed, and the arm64 APK built with package/ABI/checksum verification. APK SHA-256: `bf810bb5d5556fe85d849e7c884089feb3efb9b715c078319a97462a65d1625c`.
- This qualifies the durable-report recovery and current CI/build state only. It does not provide actual reviewed D0-D5 workloads, independent non-fixture D0 calibration/held-out/transfer data, physical-device endurance, human release attestation or a full training launch. The blueprint remains open.


### G85 durable D0 report recovery — CI qualified (2027-01-02)

- G85 now serializes the complete typed D0 acquisition/evaluation/calibration/held-out/transfer/gate report into a canonical JSON envelope with a SHA-256 digest, atomic no-overwrite persistence, strict typed reconstruction and tamper detection.
- G67's D0 campaign binding can reload that report after process restart, so pending write-ahead promotion recovery no longer depends on the original in-memory closure. The report and candidate snapshot use separate explicit paths; a missing report cannot silently promote an orphan candidate.
- Added tests for typed report round-trip, idempotent persistence, restart recovery without rerunning G85, and tampered-report rejection. Root and Android mirrors are synchronized.
- Workflow `53288872714` passed on commit `d91053e4ee5f32d0cfae573625a36221b06b1100`: **832 Python tests passed**, **353 source/test files matched byte-for-byte**, Android lifecycle JVM tests passed, and arm64 APK build/package/ABI/checksum verification passed. APK SHA-256: `bf810bb5d5556fe85d849e7c884089feb3efb9b715c078319a97462a65d1625c`.
- This closes the D0 report-persistence/restart-recovery gap at code/CI level. It does not supply the real reviewed baseline, held-out and transfer workload data, so D0 is not yet qualified on real provider data and no full D0-D5 campaign launch is claimed.


### Durable G85 report persistence and D0 restart recovery (2027-01-02)
- Added typed, digest-verified serialization for `D0FoundationalReport`, including acquisition task results, sealed evaluations, calibration, held-out acquisition, compositional transfer, gate evidence, parent digest and candidate snapshot locator.
- `bind_d0_foundational_campaign` now accepts a stable `report_path`. It persists the report before returning D0 evidence, reloads it when the binding is recreated after process death, and retries the D0 commit from that durable report without rerunning G85. An optional `candidate_state_path` allows an orphan, uncommitted snapshot to be discarded and rebuilt if the report was not durably saved.
- Report files are immutable/idempotent: identical re-persistence is accepted, changed evidence is rejected, and load verifies both envelope digest and typed reconstruction. Tests cover process-binding recreation, idempotent persistence, commit retry and tamper rejection.
- Workflow `53288870226` passed: **832 Python tests**, **353 source/test mirror matches**, Android lifecycle JVM tests passed, arm64 APK build passed, and package/ABI/checksum verification passed. APK SHA-256: `35ee79fb6afbbc8d9d6fb03515f0c8ea866ac6add005df01a2c6fbdb0af0b112`.
- The D0 binding now has a restart-safe report contract, but the Android foreground service still needs to instantiate it with stable app-private report/candidate paths and connect the complete D0-D5 campaign. No full phone training launch is claimed.


### G85 provider-backed D0 workload binding and qualification (2027-01-02)

- Added a strict G85 adapter for normalized G77-G80 provider rows explicitly annotated as foundational relational examples. It requires exact coverage of the frozen G56 split, matching group assignments, non-leaking facts, consistent task/procedure identity, and explicit positive/negative labels.
- The adapter creates G58 train/validation tasks and keeps calibration examples on separate validation groups, with sealed test evidence drawn only from the frozen test split.
- Added a D0 workload contract requiring three separately pinned and reviewed provider datasets: foundational source, held-out acquisition and cross-domain transfer. Rights, safety, privacy, benchmark and quality review must all be approved and bound to exact revisions. The G67 manifest freezes all three dataset revisions and review IDs.
- Added a durable D0 campaign builder that writes the candidate snapshot and typed report to run-specific quarantine paths, plus a full D0-D5 runner-registry assembler. It rejects missing/invalid workloads and does not create placeholder learners or evidence.
- Added end-to-end tests that execute a provider-reviewed D0 fixture, promote its durable candidate, then recover the same commit after constructing a fresh binding without rerunning the learner. Separate tests cover provider row parsing, split leakage and review-pin mismatch.
- Workflow `53290416239` passed: **844 Python tests**, **356 root/Android source/test mirror matches**, Android lifecycle JVM tests, arm64 APK build, and package/ABI/checksum verification. APK SHA-256: `7f601a7167e3638c371eb63f4250afcb3d3f569995a9b4481f10894b96dfd633`.
- The provider-backed D0 path is now assembled and CI-qualified. No actual owner-reviewed production datasets have yet been selected/streamed through the campaign, and D1-D5 still require real guided/dialogue, preference, policy, continual-learning and independent qualification workloads. Therefore no full developmental training launch is claimed.


### G74 protected execution audit integrated; G85 provider adapter qualified (2027-01-02)
- `execute_graph` now exposes a guard/observer boundary. `CognitiveController` invokes G74 before each permitted pure operation and records the operation outcome after the handler returns. Input payloads are capped by the protected kernel; oversized inputs are blocked before the handler executes.
- The controller persists each task's protected-operation hash chain inside its durable cognitive-episode record. The chain includes authorization and complete/failed/deferred outcomes; it can be verified after reload. Effectful operations remain blocked by the controller's pure-only policy until a separate user-confirmed grant flow is connected.
- Added strict persisted-chain verification and regressions for audit integrity, tampering, oversized-input rejection and non-execution. Root and Android runtime/assets/tests are synchronized.
- The G85 provider adapter now accepts only explicitly annotated relational JSONL rows, binds every row/group to the frozen G56 split, and deterministically separates train, learner-validation, calibration and sealed-test groups. It never infers relational labels from free text.
- The G67 workload-provider layer now has a typed D0 workload contract requiring three independent immutable provider pins with explicit human review, plus real D0 runner/commit binding and D1-D5 provider adapters. Regression coverage includes D0 provider binding/restart and complete six-stage callback assembly.
- Workflow `53290416239` passed: **844 Python tests**, **356 source/test mirror matches**, Android lifecycle JVM tests passed, arm64 APK built, and package/ABI/checksum verification passed.
- Remaining: actual reviewed provider datasets must be supplied for the three D0 pins and D1-D5 workloads; the Android foreground service must wire the complete campaign using stable app-private state paths; physical-device/endurance qualification remains open. No full training launch is claimed.


### G85 governed relational-provider adapter — CI qualified (2027-01-02)

- Added a strict foundational_relational_example provider schema. Each row must carry typed ground facts, positive and negative target labels, task/procedure identity, domain, family, stable experience ID, source-family group ID and source locator. Target-predicate leakage, malformed atoms and contradictory labels are rejected at intake.
- Added g85_provider_adapter.py to transform G77-G80 normalized rows plus a frozen G56 split into actual G58 FoundationalTask objects, sealed G59 test evidence and calibration evidence. It requires exact split-manifest coverage, verifies every row/group binding, reserves at least two independent validation groups for calibration, and leaves separate validation groups for acquisition validation. It does not parse prose or synthesize missing annotations.
- Added an integration regression proving the resulting provider parts execute the native G58 relational learner and G59 sealed test/calibration evaluators; D0 remains blocked until separate held-out acquisition and cross-domain transfer challenges are supplied.
- Root, Chaquopy and Android asset modules/tests are byte-identical.
- Workflow 53290515830 passed on commit 418a6ff4c4bdd553d053be5ed8113a247e3272bf: 845 Python tests passed, 356 source/test files matched byte-for-byte, Android lifecycle JVM tests passed, and arm64 APK build plus package/ABI/checksum verification passed.
- This qualifies the provider-to-G58/G59 conversion path only. No real provider dataset has yet been selected/reviewed for a live campaign; no D0 held-out/transfer gate, full D0-D5 campaign or physical-device run is claimed.


### Protected operation-kernel and provider-row integration qualification (2027-01-02)

- The shared cognitive controller now routes its native operation graph through the G74 protected kernel. It validates each operation's effect and bounded input before handler invocation, records authorization/denial and outcome events in a tamper-evident audit chain, and preserves the audit evidence in the controller episode.
- G35 execution guard/observer hooks expose pre-execution authorization and post-execution outcomes without changing the ordered typed operation graph or allowing generated code to become a host handler.
- G85 provider-row parsing is integrated with G77-G80's explicit foundational relational-example task type. The provider adapter preserves exact G56 group/split assignments and separates calibration from learner validation and sealed test evidence.
- Workflow 53290515830 passed: 845 Python tests, 356 source/test mirror matches, Android lifecycle JVM tests, arm64 APK build and package/ABI/checksum verification. APK SHA-256: 7a044356dc3af1d24502069ad19aac4fe8c91d9d3011525d231caa3012fb0663.
- This qualifies the protected-kernel/controller and provider-row paths at code/CI level. No real production provider datasets or full D0-D5 training campaign have been executed; physical-device endurance and owner-signed release qualification remain open.


### G85 provider-backed D0 completion path — full fixture qualification (2027-01-02)

- Added the governed provider-row adapter for foundational relational examples and transfer cases. Source/held-out tasks are built only from explicitly structured facts and labels; transfer cases retain typed terms and are bound to the exact sealed target test IDs and source procedure IDs.
- Added a D0 workload assembler that requires three distinct immutable provider pins, exact revision-bound rights/safety/privacy/benchmark/quality approvals, a separate held-out acquisition source, and a different target domain for compositional transfer.
- The full D0 regression now executes native G58 acquisition, G59 sealed evaluation, independent calibration, held-out acquisition, cross-domain compositional transfer, durable candidate snapshot verification and atomic compare-and-swap promotion. The complete gate passes on isolated test fixtures.
- Workflow 53291711463 passed on commit 61b9b32bd17120d208d6a022b9e25c2e2c91ec12: 849 Python tests passed, 356 root/Android source and test files matched byte-for-byte, Android lifecycle JVM tests passed, and arm64 APK build/package/ABI/checksum verification passed.
- This is full D0 pipeline qualification on controlled fixtures, not a claim that a real provider corpus has been selected, rights-reviewed or run on the phone. Full D1-D5 campaign execution, physical-device endurance, and independent G68 human release attestation remain outstanding.


### Three-source G85 provider acquisition and sealed transfer schema qualification (2027-01-02)
- The G85 provider adapter now builds all three independent D0 evidence sources from governed provider rows: foundational acquisition/calibration/test evidence, separately pinned held-out acquisition, and a cross-domain compositional-transfer challenge.
- Transfer cases use one canonical `compositional_transfer_case` schema with an explicit source procedure ID, source/target domains, typed target rule, typed ground facts, expected label and provenance locator. The adapter requires exact coverage of the frozen target test split, independent groups, every-and-only D0 source procedure coverage, and no target-predicate leakage.
- Provider intake now validates typed ground arguments for transfer facts; the fixture's target rule and facts use the same entity type so type checking is meaningful. Duplicate stale adapter implementations were removed and the root/Android mirrors aligned.
- Workflow `53291711463` passed: **849 Python tests**, **356 source/test mirror matches**, Android lifecycle JVM tests passed, arm64 APK built and package/ABI/checksum verification passed.
- This establishes the provider-to-D0 evidence adapter and its sealed split checks. It does not mean public datasets have been selected/reviewed for production or that the complete Android D0-D5 campaign has launched.


### G85 complete three-source D0 integration and checkpoint integrity — CI qualified (2027-01-02)

- Completed the provider-backed G85 D0 path across three independently pinned datasets: source acquisition, independent held-out acquisition, and a distinct cross-domain compositional-transfer dataset. The transfer builder binds each sealed target case to an exact acquired source procedure, validates target-domain identity and split/group membership, and rejects missing procedures, reused IDs, insufficient independent groups, and inconsistent target-rule metadata.
- Aligned the compositional-transfer row schema with G77-G80 intake and retained strict typed facts/rules, provenance locators and sealed test-only target cases. The full D0 regression now runs native G58 acquisition, G59 calibration/sealed evaluation, independent held-out acquisition and compositional transfer together; it verifies the complete D0 report is promotion-ready on isolated reviewed fixtures.
- Tightened provider provenance parsing so malformed IDs cannot be coerced into valid-looking strings.
- Phone-training checkpoint memory digests now hash the exact durable cognitive-state file bytes. Android independently verifies the on-disk cognitive-state and session-journal bytes plus their combined digest before accepting a checkpoint as qualified.
- Workflow `53291620075` passed on commit `fc03c3c7d94acec0360320d2d2f527a4e1621238`: **849 Python tests passed**, root/Android source and test mirrors passed byte-for-byte integrity, Android lifecycle JVM tests passed, and the arm64 APK built and passed package/ABI/checksum verification. APK SHA-256: `8db6e38ea9fb1ddbc87de03f95c1440207d9dd030efa7f84b13016097a3c85f2`.
- This is a full D0 integration qualification using isolated test fixtures. It is not evidence that owner-reviewed production datasets have been selected or run, that D1-D5 have real workload data, that the Android service has launched the complete D0-D5 campaign, or that physical-device endurance/production signing has passed. The blueprint remains open.


### G85 full provider-backed D0 promotion — CI qualified (2027-01-02)

- Extended the three-provider D0 integration regression through the complete promotion boundary: independent source, held-out and transfer datasets are assembled from reviewed normalized rows; G58 learns the source procedure; G59 validates calibration and sealed test data; held-out acquisition and cross-domain transfer both pass; the durable candidate is then promoted through the parent-digest-bound compare-and-swap helper.
- The regression verifies that the promoted live memory contains the exact qualified procedure and that the promoted digest equals the durable candidate digest. It also exercises the reviewed D0 workload contract and immutable dataset/review pins.
- Workflow `53291962946` passed on commit `771429d2c2d15deb1a08f9600bccd010177d17d6`: **849 Python tests passed**, root/Android mirror integrity passed, Android lifecycle JVM tests passed, and the arm64 APK built with package/ABI/checksum verification. APK SHA-256: `4f3a9e26077954e7bacce2f81409efc0126e804e9c8837fec60413315c5d10e0`.
- This establishes D0 end-to-end integration on isolated, explicitly reviewed test fixtures. It does not establish owner-reviewed production data, D1-D5 workload readiness, Android service execution of the full D0-D5 campaign, physical-device endurance, or G68 release attestation. The blueprint remains open.


### G60-G64 provider workload adapters — CI qualified (2027-01-02)

- Added a governed G60/G61 provider adapter. Guided demonstrations are accepted only when they exactly annotate the frozen G58 training evidence for the same task; corrections bind to an existing demonstration, its source group and task, with unique correction IDs. Dialogue scenarios require human/domain-expert authorship, typed turn expectations and exact coverage of the frozen G56 split.
- Added a G62 human-preference adapter that binds one blinded pairwise judgement and its two typed candidates to each frozen split experience. Candidate feature schemas must match the rubric; candidate/judgement identities, annotator role, evidence references, confidence, group membership and provider review are validated. The adapter rejects duplicate or out-of-split experiences and preserves separate candidate and human/expert judgement provenance.
- G64's post-training provider adapter is now exercised with the G62 dataset: it binds scenarios only to D2 candidates from the same validation experience/group and requires exact validation-split coverage, expected abstention/selection, evidence references and permission/safety outcomes.
- Added strict provider-intake schemas and regression coverage for guided demonstrations/corrections, full dialogue datasets, pairwise preference datasets, post-training scenarios, and the D0-D5 workload boundaries. Fixed the D0 staged-split binding import and corrected malformed JSONL test construction.
- Workflow `53293841730` passed on commit `9d3eafce2cd39e12f131d12712a601c03d2077bc`: **860 Python tests passed**, root/Android mirrors matched byte-for-byte, Android lifecycle JVM tests passed, and the arm64 APK built with package/ABI/checksum verification. APK SHA-256: `6522c72492733c6f90a68c2c8bf5a8d3d102f9d194081bd8c6f8688015bc8e8e`.
- This qualifies D1/D2 provider-data conversion and D3 scenario construction at code/CI level. It does not mean real owner-reviewed production datasets have been selected or executed, D4/D5 have complete provider workloads, the Android foreground service runs the full D0-D5 coordinator, or physical-device endurance/release signing has passed. The blueprint remains open.


### D4 continual-learning workload binding — CI qualified (2027-01-02)

- Added a concrete D4 workload provider that accepts the active previous ranker, reviewed new-skill and replay PreferenceDataset objects, measured resource vectors/limits, and explicit rollback/provenance verifiers. Candidate training runs inside the D4 stage using the frozen prior D0-D3 gate evidence; verifiers receive the exact previous/candidate rankers and new/replay datasets. The provider rejects missing typed data, mismatched rubrics, absent verifiers and non-D4 contexts.
- D5 remains fail-closed behind an identified independent sealed evaluator and candidate-snapshot writer. G68's Ed25519 independent-human release attestation remains separate and cannot be fabricated by the D5 runner.
- Workflow 53294563983 passed on commit 2d60fdc806ca526e464609c9dfd67a57bbbbda94: 862 Python tests passed, root/Android mirrors passed byte-for-byte, Android lifecycle JVM tests passed, and the arm64 APK built and passed package/ABI/checksum verification. APK SHA-256: d8e4db1ea9f93340601daee9c69a47020ffa1202d8f873fe683e480f9d127d73.
- D4 provider binding is now tested at code/CI level. The full Android D0-D5 service orchestration, actual reviewed production datasets, physical-device endurance and final human release attestation remain open.


### D0-D5 campaign entry-point consolidation and G67 contract repair — CI qualified (2027-01-02)

- Added `run_reviewed_d0_d5_campaign` as one durable orchestration entry point. It requires the frozen G67 manifest, authoritative cognitive store, reviewed D0 workload provider and all five real D1-D5 runners; it creates stable app-private D0 report/candidate paths, the candidate vault and the staged coordinator, then delegates every promotion to the typed gate-controlled commit boundary.
- The D0 report and candidate remain on their separate restart-safe G85 path; D1-D5 snapshots remain quarantined and can be promoted only by G67 after the corresponding gate passes. Missing stage callbacks are rejected before campaign state is created.
- Corrected the G67 staged-training model declarations so the manifest factory is a normal function and `StageContext` is restored as an immutable dataclass. This restores construction and collection for all G67 adapters and tests.
- Workflow `53305533995` passed on commit `ac66a404d4cf75dc5e46b8bc9b649212250cae0d`: **863 Python tests passed**, **363 root/Android source and test files matched byte-for-byte**, Android lifecycle JVM tests passed, and the arm64 APK built with package/ABI/checksum verification. APK SHA-256: `159d540e2f24586ad6d09ed873ce1c9982ae89b9f6fb8f240b2e1efb84637d9d`.
- This qualifies the durable campaign entry point and G67 stage contracts at code/CI level. It does not supply production-reviewed datasets, prove all D1-D5 callbacks against real owner-reviewed workloads, connect the entry point to the Android foreground service, or qualify physical-device endurance. No full phone developmental campaign is claimed.


### DACS native-resource lifecycle connected to the unified runtime — CI qualified (2027-01-02)

- Added bounded synchronization from the authoritative cognitive store into content-addressed DACS resource files for explicitly typed, provenance-bound structured knowledge, procedures and language/curriculum resources. The persistent cognitive store remains authoritative; DACS files are regenerable residency copies.
- DACS descriptors preserve resource class, task-family and domain metadata, source provenance, version and active dependencies. Metadata-only discovery precedes activation; dependency closure is bounded, integrity-checked and task-scoped. Retracted prerequisites make dependent cached resources inactive; eviction does not remove learned state.
- The unified text runtime now infers DACS resource requirements from the parsed native task family, activates matching structured resources automatically, and excludes activated records from duplicate direct-memory binding. If an automatically indexed cache resource exceeds residency limits, the runtime safely falls back to the authoritative cognitive store. Explicit caller-requested DACS activation remains fail-closed on a resource miss.
- Added regressions for native resource synchronization, dependency activation and invalidation, cache eviction/task cleanup, original provenance preservation, automatic runtime activation, and safe fallback under a cache-budget miss. Raw native user-memory text is not copied into the DACS resource cache.
- Workflow `53306839514` passed on commit `7ea35cfaa3f9bf9016a5e1096a58a0bfbd700afb`: **868 Python tests passed**, **363 root/Android source and test files matched byte-for-byte**, Android lifecycle JVM tests passed, and the arm64 APK built with package/ABI/checksum verification. APK SHA-256: `c6705f33762091f2a36ad9814aff633fe1ea7110e46c83399ab93a06d611d95d`.
- This closes the missing native structured-resource registration/activation path at code/CI level. Remote provider-resource streaming through DACS, representative-device residency/latency/endurance, and full resource-class coverage with real owner-reviewed datasets remain open. No physical-device qualification is claimed.


### Continuation audit and crash-safe DACS/resource work (2027-01-02)

- Reconciled stale UI entries: the Android application already has eight lazy pages, persisted form state, activity page restoration and low-memory eviction. The dataset/acquisition page is now named as such rather than retaining the legacy training-page name. Representative-device accessibility and lifecycle qualification remain open.
- Corrected the built-in local curriculum's user-facing identity. The bundled plan and Android controls now explicitly call it a bounded synthetic smoke-test pilot, and the service status says it is not the full provider-backed D0-D5 campaign. This prevents the old pilot from being mistaken for full developmental training.
- Extended PersistentCognitiveStore crash recovery: after obtaining its OS-backed inter-process lock, opening the store removes only abandoned temporary snapshot files matching that store's private atomic-write naming scheme. The committed snapshot remains authoritative. Added a subprocess regression that terminates immediately before atomic replacement, proves the old snapshot survives, verifies orphan cleanup on reopen, and confirms subsequent writes work.
- Added DemandActivatedSubsystems.register_streamed_resource: callers can pass an already-reviewed, immutable provider/resource byte stream; DACS enforces byte and chunk budgets, computes SHA-256 while writing, verifies an optional pinned digest, installs a content-addressed payload atomically, and registers the resource metadata. It does not fetch URLs, authenticate providers, or download full corpora; those remain caller responsibilities. Regression tests cover successful reload, byte/chunk limits, digest mismatch and partial-stream cleanup.
- Mirrored changed Python modules and tests to Chaquopy and Android assets. No GitHub Actions/workflow file was created or modified.
- Last fully successful pre-change qualification: workflow 53308568121, commit 2023474fadfb8e6631a89fab869e25e320ca11f6: 891 Python tests passed, 366 source/test files matched across all Android mirrors, and Android lifecycle tests plus arm64 APK build/package verification passed. The crash-recovery, DACS-streaming and UI-label changes recorded in this entry are newer and still require requalification; no pass is claimed for them yet.
- The full Android D0-D5 campaign is still not connected to TrainingService. The current built-in local start action remains a synthetic pilot; actual D0-D5 requires owner-reviewed pinned datasets for D0-D4 and a genuine independent sealed D5 evaluator. No full training launch is claimed.


### Provider-backed programming procedure acquisition and DACS provenance (2027-01-02)

- The source-specific Python task adapter now accepts only one direct, literal `assert function(args) == expected` form (or an already typed args/kwargs/expected object). HumanEval-style body-only canonical solutions are combined with their source-provided function prompt only when the result parses as exactly one top-level function. Arbitrary executable test code, dynamic calls, non-literal values and unsupported test forms are rejected; no provider code or test string is executed by the host Python runtime.
- The on-device staged-dataset learner now recognizes typed `programming_task` rows. It builds a deterministic group-disjoint G56 train/validation/sealed-test manifest, verifies every source-provided reference solution against its typed tests, and promotes only the training partition's verified procedures through an isolated candidate store and atomic parent-digest compare-and-swap. Validation and sealed-test rows are evaluated but never learned. Full reviewed dataset metadata is now preserved in the staged sidecar and reloaded for G56 qualification. The report explicitly says this acquires source-provided reference procedures; it does not claim code generation or broad programming competence.
- DACS streamed-resource descriptors now preserve and persist both source identity and source locator. Stream registration requires pinned provenance in addition to bounded byte/chunk counts and optional SHA-256 verification. Existing catalogue entries remain backward-compatible through optional provenance fields.
- Regression coverage now includes MBPP/HumanEval-style assertion normalization, rejection of executable test payloads, phone staged programming acquisition with held-out group partitions, and DACS provenance persistence. Root/Chaquopy/asset mirrors are byte-identical.
- The immediately preceding code qualification on commit `52578d1e17bff7d97f34222fd82f489288cd0863` passed **898 Python tests** and **366 mirrored source/test files**. Android lifecycle and arm64 build status for that run is still being checked; the DACS provenance additions in this entry are newer and require another complete run. No workflow file has been created or modified.
- Remaining programming work: adapt more source formats safely, integrate additional languages only with their own bounded interpreters/evaluators, teach algorithm construction and debugging rather than merely acquiring verified references, and connect the learner to the full D0-D5 campaign. These remain open.
