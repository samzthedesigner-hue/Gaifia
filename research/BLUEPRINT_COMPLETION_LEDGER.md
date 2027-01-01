# Gaifia Blueprint Completion Ledger

Purpose: Complete the authoritative Gaifia cognitive architecture and mobile/runtime blueprint before beginning the separate post-blueprint capability programme.

Explicit exclusion: AI-assisted training in which an external AI teacher submits or curates datasets. This remains deferred by the founder's instruction. Ordinary governed dataset discovery, user-provided data, provider streaming, ingestion and Gaifia-native learning remain in scope.

Architecture constraints: one autonomous controller; one shared provenance-aware cognitive state; one learning system; demand-activated specialist workers; modular-monolith first; sequential execution before bounded parallelism; CPU-first; no Transformer, MoE, Mamba, pretrained weights, external LLM core, or downloaded model weights. Workers return proposals; only the coordinator can commit durable state.

## Verified implementation snapshot

| Area | Current evidence | Status |
|---|---|---|
| G0-G60 sequence | 447-test regression passed on commit 9a8463df7b35c7fa6ada73455c5db0941f6de40e | Implemented prototypes; not equivalent to all blueprint acceptance criteria |
| DACS v2 | Metadata catalogue, bounded dependency-aware activation, SHA-256 checks, cold/warm/hot residency, JSONL streaming, task-scoped release; mirrored Android | Engine implemented; device-scale profiling and end-to-end app use remain |
| Unified runtime | Coordinates DACS, planner, controller, workspace, consolidation and proposal-only workers | Partial; plan candidates/factories remain host supplied and no full natural-language agent loop exists |
| Specialist workers | Sequential proposal-only coordinator | Partial; task coverage, scheduling, cancellation, isolation and acceptance evidence remain |
| Shared memory views | Persistent store, episodic/workspace/procedure/consolidation components | Partial; full lexical, semantic, procedural, meta-procedural and dependency-aware revision lifecycle needs qualification |
| Training/data lifecycle | G55-G60 contracts, governance, streaming intake, narrow registered adapters | Partial; broad domain schemas/learners and provider-to-learner streaming remain |
| Android application UI | One long vertically scrolling screen in MainActivity.kt | Pages not implemented; no real navigation or per-page lazy construction |
| Android runtime lazy loading | DACS engine copied into Android runtime | Engine exists; page-level lazy rendering is separate and unfinished |
| External AI teacher/data submission | Deliberately deferred | Excluded as requested |
| Device-level performance | CI tests only; no representative phone endurance/memory/latency profile | Not verified |

## Completion order (blueprint only)

1. Application pages and UI lifecycle: replace the single long scrolling form with distinct pages for overview/status, cognitive runtime, training, datasets/acquisition, memory/knowledge, resource residency, evaluation/diagnostics and settings. Construct page content only on first visit; retain lightweight page state; release view trees and transient data when appropriate. Preserve training/service state across navigation and activity recreation. Add loading, empty, error, permission, offline and cancellation states, accessible navigation and Android back behavior. Verify on target Android device/API.

2. DACS and lazy resource lifecycle: finish end-to-end registration and activation of runtime resources, knowledge partitions, procedures, language constructions and curriculum resources. Prove metadata-only discovery, bounded dependency closure, integrity checks, byte budgets, warm/hot eviction, cold reload and task cleanup. Learned state must remain durable when a resident resource is evicted. Add concurrency/cancellation/restart tests and real phone RSS/CPU/latency/storage measurements. Keep provider datasets remote; stream bounded pages without mirroring full corpora.

3. Unified cognitive runtime: complete the single controller/scheduler path from input interpretation through inquiry, resource selection, planning, execution, evidence checking, memory revision, response and stop/abstain. Remove host-supplied plan dependence where the blueprint requires native selection. Enforce shared budgets and sequential workers initially.

4. Memory and knowledge: complete logical views over one authoritative provenance-aware store: working, episodic, semantic, procedural, meta-procedural and lexical/constructional. Complete versioning, contradiction handling, dependency invalidation/recomputation, selective forgetting, consolidation, rollback and restart recovery. Prove cross-view consistency and no knowledge loss on cache eviction.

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
