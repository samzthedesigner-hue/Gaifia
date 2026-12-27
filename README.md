# Gaifia — Lightweight Developmental AI Research

**Status:** Research and architecture definition  
**Research baseline date:** 2026-12-26  
**Target architecture milestone:** 2026-12-31  
**Initial interface:** Text only  
**Primary constraint:** No pretrained model weights, neural networks, Transformers, external AI APIs, or large-model downloads in the core intelligence.

Gaifia investigates whether a compact, non-neural computational architecture can progressively acquire language, concepts, knowledge, reasoning procedures, and new problem-solving capabilities on ordinary consumer hardware.

Teaching and file ingestion are acquisition channels, not intelligence by themselves. Acquired information must be interpreted, structured, connected, tested, and used in new situations. Planned sources include curated public datasets (initially discoverable through Hugging Face), human teaching, Gaifia's own experience, and optional AI-generated teaching material. All sources use the same provenance-aware learning lifecycle; no external AI is required for core inference or learning.

## Core research hypothesis

Capabilities may develop through the interaction of:
- compact general computational operations;
- explicit, revisable representations of meaning and knowledge;
- experience-driven procedural learning;
- bounded reasoning and metareasoning;
- integrated memory consolidation, correction, and controlled forgetting;
- construction and validation of new procedures.

This is a hypothesis, not an established result. Intelligence still has computational and information-theoretic costs.

## Non-goals

- No pretrained model or external LLM API as core intelligence. Optional AI-assisted teaching may propose material only under explicit opt-in, independent verification, and cost/privacy limits.
- No API wrapper presented as independently developed AI.
- No TF-IDF, fuzzy matching, vector search, or RAG as the intelligence mechanism. Retrieval may support memory.
- No equating stored facts/documents with understanding.
- No human-level or frontier-model claims without reproducible evidence.
- No separate coding brain; programming is a planned competence of the same shared cognitive architecture, introduced through staged and testable capabilities.

## Research documents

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
- [Integrated cognitive architecture specification](research/INTEGRATED_COGNITIVE_ARCHITECTURE.md)
- [Demand-activated cognitive subsystems (lazy knowledge and competence loading)](research/DEMAND_ACTIVATED_COGNITIVE_SUBSYSTEMS.md)
- [Resource-bounded training and portable execution](research/RESOURCE_BOUNDED_TRAINING_AND_PORTABLE_EXECUTION.md)
- [External learning sources and optional AI-assisted development](research/EXTERNAL_LEARNING_SOURCES_AND_AI_ASSISTED_DEVELOPMENT.md)
- [Evaluation and test plan](research/EVALUATION_AND_TEST_PLAN.md)
- [Decision log](research/DECISIONS.md)

## Current architecture direction

A protected, compact primitive kernel works with a developmental competence layer. The system has one shared experience-to-competence lifecycle, applied to typed knowledge: declarative, lexical/constructional, procedural, and meta-procedural. Memory preserves specific episodes and revisable abstractions. The system may develop linked representational views when its current representation proves inadequate. New procedures and representations must pass validation and held-out transfer before promotion.

A literally empty program cannot parse teaching commands or arbitrary English. "Empty" means no pretrained model or preloaded domain knowledge, not zero built-in computational operations.

## Milestones

1. **By 2026-12-31:** Complete an evidence-based architecture, subsystem contracts, learning lifecycle, memory model, test plan, resource strategy, and implementation roadmap.
2. **After architecture approval:** Build isolated prototypes and run reproducible CPU tests and bounded learning jobs on GitHub-hosted runners, subject to private-repository usage limits.
3. **Later:** Integrate prototypes into one text-based cognitive system; measure generalization, learning transfer, reliability, memory growth, latency, and resource use.

## Verified status — 2026-12-26

- Research and design documents have been committed and fetched back for verification.
- No AI implementation exists yet.
- No empirical AI capability tests have been run.
- The GitHub Actions infrastructure probe completed successfully once: 2 visible CPUs, about 7.74 GiB MemTotal reported by `/proc/meminfo`, and about 13.12 GiB free root filesystem at sample time. This is a one-time infrastructure observation, not a guaranteed quota or AI training test; details and caveats are documented in the resource plan.
- Hugging Face dataset discovery, licence/provenance gates, bounded streaming, and optional AI-assisted teaching are specified but not implemented.
- No Hugging Face dataset has been imported; no external AI teacher has been connected.
- Gaifia correctness and learning CI remain deferred until executable P0 code and a real test harness exist.
- Research findings, design proposals, hypotheses, and measured results are kept distinct.

- [First executable learning engine and experiment specification](research/FIRST_EXECUTABLE_LEARNING_ENGINE.md)

## Next executable phase — 2026-12-27

The next work is implementation and falsification, not additional infrastructure selection:
1. Build G0 typed terms, provenance, budgets, deterministic serialization and a test harness.
2. Build G1 positive-rule reasoning and proof traces.
3. Compare incremental insertion/retraction with full recomputation.
4. Prototype bounded generate-test-constrain rule induction and measure held-out transfer.
5. Add mock-tool learning only after the protected execution boundary exists.

The first curriculum uses controlled synthetic relational tasks. Hugging Face streaming and broader public datasets remain planned acquisition channels, not a substitute for a working learner.

**Current status:** the new learning-engine document, decisions D72–D78 and tests T76–T85 are research specifications only. No Gaifia source code, dataset ingestion, inference benchmark or learning run has been completed.


## Executable implementation status — 2026-12-27

**G0 substrate: initial implementation committed; CI verification pending.** The repository now contains a small Python package under `gaifia/` with typed terms/atoms, provenance-bearing cognitive records, record dependency checks, deterministic canonical JSON and SHA-256 digests, versioned status changes, and explicit step/candidate/record/time budgets. Unit tests are in `tests/test_g0_substrate.py`; GitHub Actions runs them on relevant pushes and pull requests.

**Scope limits:** the store is currently in-memory; persistence/checkpoint recovery, inference, rule learning, incremental updates, language understanding, tools and autonomous research are not implemented. This G0 substrate is not evidence of learning or intelligence. The first CI run must pass before proceeding to G1.


## Executable progress — G0 and G1 (2026-12-27)

- G0 trusted substrate implemented in `gaifia/core.py`.
- G1 initial positive relational inference implemented in `gaifia/reasoning.py`: typed unification, safe function-free Horn rules, bounded forward chaining and proof traces.
- Tests: 10 G0 + 7 G1 tests passed in the GitHub Actions test step.
- An early serialization bug and a partial-binding join bug were exposed by CI and fixed; regression coverage was added.
- This is initial substrate/inference correctness only. Rule induction, incremental updates, durable persistence, language, tools and autonomous research remain unimplemented. See [implementation report](research/G0_G1_IMPLEMENTATION_REPORT.md).


## G2 progress — 2026-12-27

A semi-naive delta evaluator has been added in `gaifia/incremental.py`, retaining the original G1 evaluator as a reference oracle. It is designed to avoid repeating joins whose premises were all already known in earlier rounds. Differential tests compare closures and count join attempts. The G2 CI run is pending confirmation; see [G2 incremental inference](research/G2_INCREMENTAL_INFERENCE.md).

 
**G3 — bounded rule induction:** `gaifia/induction.py` now searches a small typed grammar of two-link binary relation compositions from positive and negative examples. Candidates remain proposals; tests are specified for held-out application to new entities. Execution and CI verification are pending, and this narrow prototype is not general learning.
