# Memory and Concept Development — Gaifia

**Status:** Research-derived design proposal; not implemented  
**Date:** 2026-12-26

## 1. Design objective

Memory is not a passive transcript archive or an external retrieval database. It is the evolving state from which Gaifia interprets context, forms expectations, solves tasks, learns procedures, and revises beliefs.

The design must support several complementary forms of memory without creating isolated intelligence modules.

## 2. Memory forms and their roles

### Working memory
Temporary active state for the current task:
- goal and subgoals;
- current interpretation candidates;
- assumptions and unresolved questions;
- selected facts/procedures;
- intermediate results;
- remaining resource budget.

Working memory is bounded and task-scoped. It should be reconstructible from durable episode/provenance records where necessary.

### Episodic memory
Records particular interactions and problem-solving experiences:
- what was presented;
- context and goal;
- what Gaifia interpreted;
- what it attempted;
- intermediate reasoning;
- outcome and feedback;
- resource cost and source reliability.

Episodes preserve detail. They are not automatically generalized into universal facts.

### Semantic/conceptual memory
Stores generalized concepts, relations, propositions, schemas, and theories. Every generalized item links back to supporting episodes and counterexamples. Competing or context-specific concepts may coexist.

### Procedural memory
Stores validated methods, task procedures, inference routines, and language operations. Each procedure has typed inputs/outputs, preconditions, effects, evidence, scope, tests, resource profile, version, and rollback data.

### Meta-procedural memory
Stores validated strategy-selection and control knowledge: when to decompose, which inference to try, when to retrieve an episode, when to ask a question, and when to stop. Initially this is a restricted policy representation, not unrestricted self-modifying control code.

### Lexical/constructional memory
Stores word senses, morphology, grammatical constructions, compositional mappings, and examples. It is linked to semantic concepts and discourse context rather than being a detached dictionary.

These are logical memory views over a shared provenance-aware store. They need not be separate databases or processes.

## 3. Shared record envelope

All durable memory items should carry a common envelope:
- immutable item identifier;
- typed payload;
- origin episode/source;
- creation and revision sequence;
- context and scope;
- supporting and contradicting evidence links;
- dependencies and derived-item links;
- status (candidate, supported, disputed, superseded, retracted);
- validation record;
- resource and access metadata.

The payload differs by memory type. The shared envelope enables common audit, consolidation, revision, and forgetting policies.

## 4. Encoding and immediate acquisition

On receipt of new input:
1. Preserve a compact episode before interpretation is finalized.
2. Construct candidate meanings and mark ambiguity.
3. Extract explicit facts, corrections, examples, and task outcomes.
4. Link them to current concepts and beliefs without silently overwriting.
5. Update the active workspace immediately.
6. Mark uncertain generalizations as candidates.

Immediate acquisition means new information can be used in the current task when its status permits. It does not mean every statement becomes a trusted long-term belief.

## 5. Consolidation as re-representation

Consolidation should not be a simple move from a short-term table to a long-term table. It is a process of reorganizing representations:
- link repeated episodes;
- identify shared structure;
- form or revise concepts;
- compress repeated successful traces into procedures;
- preserve exceptions and counterexamples;
- update dependencies and indexes;
- test the resulting memory against prior tasks.

A generalized schema and its detailed source episodes should coexist. Research on knowledge construction warns that schemas improve integration but can also encourage false generalization; memory should remain flexible and evidence-linked.

## 6. Retrieval and reconsolidation

Retrieval is an active operation:
1. Select potentially relevant memories using typed relations, context, goals, and indexed links.
2. Check scope and status before use.
3. Instantiate a general concept/procedure in the current context.
4. Compare the retrieved expectation with new evidence.
5. If mismatch occurs, create a revision candidate rather than silently mutating the source.
6. Preserve the previous version and record the new evidence.

A retrieved memory should not become more certain merely because it was retrieved repeatedly. Repetition of the same source is not independent evidence.

## 7. Forgetting and resource control

Forgetting is selective memory management, not arbitrary deletion:
- retain high-value evidence and source episodes;
- merge duplicate indexes without destroying provenance;
- archive low-utility detail while preserving recoverability;
- reduce priority of stale or repeatedly irrelevant items;
- retract invalid conclusions and dependent results;
- never erase a contradiction simply to simplify the graph.

Candidate prioritization signals may include reuse, predictive value, novelty, reliability, task relevance, storage cost, and contradiction rate. No single numeric scoring formula is selected yet. Begin with transparent deterministic rules and measure them.

## 8. Concept formation and revision

A concept should be represented as a revisable hypothesis with:
- defining relational structure;
- variable slots and constraints;
- positive examples;
- negative examples and near misses;
- scope/context conditions;
- predicted properties;
- links to source episodes;
- alternatives and unresolved distinctions.

Operations:
- **Generalize:** identify invariant structure across episodes.
- **Specialize:** add a condition when counterexamples expose overbreadth.
- **Split:** separate cases previously grouped together.
- **Merge:** combine concepts only when distinctions are not useful or supported.
- **Relate:** propose a higher-order relation between concepts.
- **Retire:** mark a concept superseded while preserving its history.

A concept is useful when it supports new classification, prediction, explanation, or action—not simply because examples can be grouped.

## 9. Memory consistency and belief revision

When evidence conflicts:
- retain both claims with provenance and scope;
- distinguish genuine contradiction from different time/context/meaning;
- identify conclusions depending on the disputed claim;
- suspend or qualify affected conclusions;
- generate targeted tests or clarification requests;
- promote a revision only when evidence and rules justify it.

Avoid a single universal confidence score until the evidence model is specified. Distinguish source reliability, derivation strength, scope match, recency, and independence.

## 10. Unified memory operation

All memory types use the same lifecycle:
`encode -> index/link -> activate -> use -> evaluate -> consolidate/revise/archive`

The operations differ by type:
- episodic memory retains event detail;
- semantic memory abstracts;
- procedural memory compresses action sequences;
- meta-procedural memory abstracts control choices;
- lexical memory maps forms to constructions and meanings.

This preserves a unified cognitive system while respecting the different structures of what is learned.

## 11. Research basis

- van Kesteren & Meeter (2020), schema construction, encoding, consolidation, retrieval, reconsolidation, and false generalization: https://www.nature.com/articles/s41539-020-0064-y
- *Dimensions and mechanisms of memory organization* (2021), temporal, spatial, and conceptual similarity as organizing dimensions: https://pmc.ncbi.nlm.nih.gov/articles/PMC8416710/
- *Cognitive neuroscience perspective on memory* (2023), systems consolidation and distributed representations: https://pmc.ncbi.nlm.nih.gov/articles/PMC10410470/
- Gilboa & Moscovitch (2021), multiple forms of event and semantic representations can coexist: https://www.sciencedirect.com/science/article/pii/S0896627321002919
- *Learning and Consolidation as Re-representation* (2019), hierarchical memory construction without predefined ontologies as a theoretical proposal: https://pmc.ncbi.nlm.nih.gov/articles/PMC6503081/
- Langley et al. (2009), cognitive architecture requirements including memory, language, learning, and reflection: https://cdn-dev.vanderbilt.edu/t2-my-dev/wp-content/uploads/sites/484/2023/08/CognitiveArchitecturesLangleyLairdRogers.pdf

Neuroscience findings are inspiration and constraints, not a direct implementation recipe. Gaifia is not intended to simulate brain anatomy.

## 12. Acceptance tests

- Working memory remains bounded and task-scoped.
- Episode records preserve the original source and outcome.
- A generalized concept links to its source episodes and counterexamples.
- Consolidation improves a held-out task without destroying episode detail.
- A correction changes the relevant belief while preserving prior versions.
- Retrieval checks scope and does not inflate confidence through repetition.
- Retraction invalidates dependent conclusions.
- Archival reduces active memory cost without destroying auditability.
- Conflicting context-specific claims coexist without false contradiction.
- Memory growth, lookup cost, consolidation cost, and recovery are benchmarked over long sequences.
