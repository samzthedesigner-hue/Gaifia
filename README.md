# Gaifia — Lightweight Developmental AI Research

**Status:** Research and architecture definition  
**Research baseline date:** 2026-12-26  
**Target architecture milestone:** 2026-12-31  
**Initial interface:** Text only  
**Primary constraint:** No dependency on pretrained model weights, neural networks, Transformers, external AI APIs, or large-model downloads for the core intelligence.

Gaifia is an experimental effort to investigate whether a compact, non-neural computational architecture can progressively acquire language, concepts, knowledge, reasoning procedures, and new problem-solving capabilities on ordinary consumer hardware.

The goal is not to build a document-search chatbot. Teaching and file ingestion may be supported as acquisition channels, but acquired information must be interpreted, structured, connected, tested, and made usable by the system.

## Core research hypothesis

A system's capabilities need not be determined by a fixed neural parameter count. They may instead develop through the interaction of:
- a compact set of general computational operations;
- explicit, revisable representations of meaning and knowledge;
- experience-driven procedural learning;
- bounded reasoning and metareasoning;
- memory consolidation, correction, and controlled forgetting;
- the ability to construct and validate new procedures.

This is a hypothesis to test, not an established result. Intelligence still has computational and information-theoretic costs; the project does not assume unlimited capability or zero-cost reasoning.

## Non-goals and exclusions

- Do not bundle or call pretrained language models as the core intelligence.
- Do not disguise an API wrapper as an independently developed AI.
- Do not make TF-IDF, fuzzy matching, vector search, or RAG the intelligence mechanism. Retrieval may later be used as a supporting memory operation.
- Do not equate stored facts, rules, or documents with understanding.
- Do not claim human-level or frontier-model-level capability without reproducible evidence.
- Do not begin with code generation; the first target is text understanding and response.

## Research documents

- [Research summary](research/RESEARCH_SUMMARY.md)
- [Architecture proposal](research/ARCHITECTURE_PROPOSAL.md)
- [Evaluation and test plan](research/EVALUATION_AND_TEST_PLAN.md)
- [Decision log](research/DECISIONS.md)
- [Deep research phase 1](research/DEEP_RESEARCH_PHASE_1.md)

## Milestones

1. **By 2026-12-31:** Complete an evidence-based architecture, subsystem contracts, learning lifecycle, test plan, resource budget, and implementation roadmap.
2. **After architecture approval:** Build small isolated prototypes and run reproducible CPU tests on GitHub-hosted runners.
3. **Later:** Integrate the prototypes into one text-based cognitive system; measure generalization, learning transfer, reliability, memory growth, latency, and resource use.

## Current verified status (2026-12-26)

- Repository inspected: private repository, default branch `main`, currently empty before this research bootstrap.
- Research review started using published work and official project documentation.
- No AI implementation exists in this repository yet.
- No empirical AI capability tests have been run. The test plan distinguishes proposed tests from measured results; no result will be invented.


## Deep research update (2026-12-26)

The first deep research phase is documented in [DEEP_RESEARCH_PHASE_1.md](research/DEEP_RESEARCH_PHASE_1.md). It adds evidence and design implications from Soar chunking, NARS/OpenNARS resource-bounded reasoning, inductive logic programming, counterexample-guided program synthesis, compositional semantics, grammar induction, and case-based reasoning.

**Current direction:** a protected, compact primitive kernel plus a developmental layer that can learn concepts, language constructions, procedures, and meta-procedures. A literally empty program cannot understand arbitrary teaching language; “empty” means no pretrained model or preloaded domain knowledge, not zero built-in computational operations.

No implementation or empirical capability tests have been run. The current work is research and design only.

- [P0 technical design](research/P0_TECHNICAL_DESIGN.md)
