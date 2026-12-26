# Architecture Proposal — Gaifia

**Status:** Research proposal; not implemented  
**Date:** 2026-12-26  
**Target:** Text-first, non-neural, incrementally learning cognitive system

## 1. Design principles

1. **Capability is not parameter count:** no fixed neural parameter array defines the system's intelligence. Capabilities are evaluated through acquired knowledge, procedures, reasoning performance, and generalization.
2. **Not resource-free:** all operations consume finite CPU time and memory. Every search and inference process must be budgeted.
3. **One integrated cognitive system:** memory, language, reasoning, learning, and metacognition are coordinated components, not independent chatbots.
4. **Learning changes usable competence:** importing information alone does not count as learning. The system must demonstrate application and transfer.
5. **Evidence before promotion:** newly inferred knowledge and learned procedures remain provisional until checked.
6. **Inspectable and reversible:** every learned item has provenance, version history, and a rollback path.
7. **No hidden model dependency:** no pretrained model, LLM API, Transformer, or neural embedding model in the core.
8. **Graceful uncertainty:** ask, qualify, or abstain rather than fabricate.

## 2. Proposed functional architecture

```text
                    TEXT / TEACHING / DOCUMENT INPUT
                                  |
                                  v
                     LANGUAGE INTERPRETATION
             lexical + syntax + semantics + discourse
                                  |
                                  v
                     CANDIDATE MEANING GRAPH
                                  |
                         ambiguity / grounding
                                  |
                                  v
                      COGNITIVE WORKSPACE
                goals, context, assumptions, subgoals
                                  |
                    +-------------+-------------+
                    |             |             |
                    v             v             v
              KNOWLEDGE       EXPERIENCE     PROCEDURAL
               MEMORY           MEMORY         MEMORY
                    |             |             |
                    +-------------+-------------+
                                  |
                                  v
                       REASONING SCHEDULER
           deduction / induction / abduction / analogy /
             decomposition / clarification / procedure use
                                  |
                                  v
                       VALIDATION & CRITIC
           evidence / counterexamples / invariants / tests
                                  |
                    +-------------+-------------+
                    |                           |
                    v                           v
              CONSOLIDATE                 REJECT / REVISE
          knowledge or procedure          retain failure trace
                    |                           |
                    +-------------+-------------+
                                  |
                                  v
                       LANGUAGE REALIZATION
                                  |
                                  v
                             TEXT OUTPUT
```

The diagram represents functional responsibilities, not a required process-per-box implementation.

## 3. Core data model (proposed)

### 3.1 Concept
- stable identifier;
- preferred label and aliases;
- type/category;
- defining attributes;
- related concepts;
- examples and counterexamples;
- source/provenance;
- confidence and scope;
- revision history.

### 3.2 Proposition / belief
- subject, relation/predicate, object/value;
- quantifier and modality;
- polarity/negation;
- temporal and contextual scope;
- evidence references;
- confidence or support status;
- status: candidate, supported, disputed, retracted;
- derivation graph and version.

Do not collapse uncertainty into a single unqualified true/false flag.

### 3.3 Event / episode
- context and goal;
- interpreted problem;
- assumptions;
- steps and operations attempted;
- intermediate states;
- result and external feedback;
- success criteria;
- source and timestamp;
- known failure modes.

### 3.4 Procedure
- typed name and description;
- preconditions;
- input/output schema;
- restricted operation sequence or declarative program;
- expected effects and invariants;
- evidence episodes;
- positive and negative test cases;
- generalization scope;
- resource budget;
- version, status, and rollback pointer.

A procedure must not execute arbitrary host-language code. Start with a small safe domain-specific operation set.

## 4. Processing and learning contracts

### Language interpretation
Input -> one or more candidate structured meanings + ambiguity markers. Must not force a single parse when evidence is insufficient.

### Knowledge integration
Candidate meaning -> conflict/provenance checks -> supported or provisional knowledge. Never silently overwrite a conflicting belief.

### Reasoning
Goal + workspace + relevant knowledge -> candidate inference steps. Every conclusion records premises and inference type.

### Procedure induction
A successful, repeatable problem-solving trace -> candidate procedure. Candidate is tested against original examples, counterexamples, and held-out structurally related cases before activation.

### Experience learning
Interaction -> episode record -> outcome/feedback -> possible memory or procedure update. Conversation transcript storage alone is not an accepted learning result.

### Consolidation
Batch candidate updates -> validate dependencies -> run regression suite -> atomically promote or roll back.

## 5. Reasoning scheduler

The scheduler selects operations based on:
- current goal and unresolved subgoals;
- available evidence and relevant concepts;
- uncertainty and contradiction;
- estimated cost;
- expected information gain or expected progress;
- remaining CPU/time/memory budget.

Initial operation families:
1. Unification and variable binding.
2. Deductive rules with explicit provenance.
3. Inductive hypothesis generation from examples.
4. Abductive explanation generation.
5. Contradiction and belief revision.
6. Analogy/case reuse with structural alignment.
7. Goal decomposition and subgoal planning.
8. Clarification-question generation.
9. Restricted procedure synthesis and testing.

No unrestricted exhaustive search. Every operation must support cancellation, depth limits, and a budget.

## 6. Language strategy

Language is the highest-risk component. A non-neural system must not assume that a hand-built dictionary and keyword matcher provide general English understanding.

Proposed staged scope:
1. Tokenization, morphology, lexical categories, and controlled vocabulary.
2. Basic phrase and clause structure.
3. Semantic roles, entity/event representation, tense/aspect, negation, modality, and quantification.
4. Coreference and discourse context.
5. Conditional, comparative, causal, and multi-clause composition.
6. Ambiguity handling and clarification.
7. Incremental vocabulary and construction learning from examples.

Use grammar and semantic constraints as scaffolding, but evaluate coverage on unseen, naturally phrased sentences. Keep the parser replaceable and do not let it dictate the whole cognitive architecture.

## 7. Procedure development and self-modification safety

The AI may propose new reasoning procedures, but the initial system architecture and trusted primitive operations remain protected.

Promotion pipeline:
1. Generate a candidate in a restricted DSL.
2. Static type and resource validation.
3. Execute in a sandbox with deterministic limits.
4. Run training examples and adversarial counterexamples.
5. Run held-out transfer tests.
6. Check for regressions in prior skills.
7. Require minimum evidence and record provenance.
8. Promote with a version identifier or reject.
9. Preserve rollback and an audit trace.

The system must not rewrite its own runtime, bypass its sandbox, or modify its evaluator.

## 8. Resource strategy

Initial target is an ordinary 8 GB RAM laptop; Android is a later constrained deployment target. These are design targets, not measured requirements.

- CPU-first deterministic operations.
- Bounded working memory.
- Lazy loading and compact serialized records.
- Indexed symbolic relations where justified.
- Incremental updates rather than full rebuilds.
- Search pruning and reasoning budgets.
- Consolidation during idle periods where available.
- Instrument peak resident memory, CPU time, latency, and persistent storage.
- Avoid unbounded graph traversal, rule firing, and synthesis.

Set concrete limits only after baseline prototypes are measured on GitHub-hosted CPU runners and a representative local device.

## 9. Prototype sequence

**P0 — Meaning and inference kernel:** structured propositions, variables, unification, provenance, simple deduction, and contradiction reporting. No natural-language claims yet.

**P1 — Experience-to-procedure learning:** solve a bounded task, derive a restricted procedure, and demonstrate transfer to held-out cases.

**P2 — Incremental knowledge integration:** teach facts and examples; detect conflicts, revise beliefs, and preserve provenance.

**P3 — English slice:** handle a deliberately limited but compositional English subset; measure parse coverage and ambiguity.

**P4 — Integrated text loop:** question -> interpretation -> reasoning -> answer -> feedback -> learning -> regression.

**P5 — Procedure invention:** bounded synthesis of new safe procedures and measured capability transfer.

Each phase must have passing tests before integration into the next.

## 10. Explicit non-claims

This proposal does not establish that the system will match frontier LLMs, understand unrestricted English, or become generally intelligent. It defines a falsifiable engineering programme for testing whether non-neural developmental learning can produce useful, increasingly general text intelligence under consumer-hardware constraints.
