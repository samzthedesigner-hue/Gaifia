# Unified Learning Mechanism — Gaifia

**Status:** Research-derived architecture proposal; not implemented  
**Research date:** 2026-12-26  
**Purpose:** Define one shared learning lifecycle capable of improving declarative, linguistic, procedural, and meta-procedural competence without pretending these knowledge types are identical.

## 1. Main design decision

Gaifia should use **one shared experience-to-competence learning operator**, applied to different typed knowledge objects. It should not use four disconnected learning engines, nor force every kind of learning into one undifferentiated representation.

The shared operator is:

`experience -> interpretation -> comparison -> candidate change -> validation -> consolidation -> monitored use`

Every update must answer:
- What changed?
- Which evidence supports the change?
- What scope does it apply to?
- What counterexample would invalidate it?
- What existing knowledge depends on it?
- What held-out task demonstrates useful transfer?
- How can it be revised or rolled back?

The operator is shared; the hypothesis generators, validators, and acceptance criteria are type-specific.

## 2. Typed learning targets

| Learning target | Candidate change | Example |
|---|---|---|
| Declarative | concept, relation, event, belief, causal hypothesis | Learn that a particular material conducts electricity |
| Lexical/constructional | word sense, grammatical construction, compositional mapping | Learn a new meaning of "charge" from contrasting examples |
| Procedural | reusable task method or inference procedure | Learn a multi-step method for comparing quantities |
| Meta-procedural | policy for selecting, combining, decomposing, or stopping methods | Learn when to ask for clarification rather than guess |

These types share provenance, versioning, scope, dependency tracking, and validation interfaces. Their internal forms remain distinct.

## 3. Shared learning lifecycle

### Stage A — Capture an episode
Store a compact episode containing input, context, current goal, active assumptions, candidate interpretations, actions, intermediate states, result, feedback, resource cost, and provenance. Avoid storing an entire transcript as the only learning product.

### Stage B — Interpret and classify
Map the episode into structured observations. Preserve multiple interpretations when ambiguous. Identify which learning targets may be affected; one episode may update more than one target.

### Stage C — Compare against current competence
Find agreement, novelty, contradiction, prediction error, and unexplained structure. A mismatch is a signal to investigate, not automatic proof that old knowledge is wrong.

### Stage D — Generate candidate changes
Use bounded generators:
- generalize common structure across examples;
- distinguish examples from counterexamples;
- propose a relation or concept boundary;
- propose a lexical sense or construction;
- compress a successful trace into a procedure;
- propose a strategy-selection condition.

Candidate generation is not acceptance. Keep multiple candidates if evidence underdetermines the answer.

### Stage E — Validate by target type
- Declarative: consistency, provenance, scope, entailment, alternative explanations.
- Lexical/constructional: contrastive examples, minimal pairs, composition, ambiguity, held-out sentences.
- Procedural: type checks, preconditions, replay, counterexamples, held-out tasks, resource limits.
- Meta-procedural: compare against baseline strategy selection on held-out tasks and changed conditions.

### Stage F — Consolidate
Promote only candidates that meet evidence thresholds. Preserve episode-specific details even when a generalized concept or procedure is created. Update dependency links atomically; invalidate dependent conclusions when their support is withdrawn.

### Stage G — Monitor and revise
Track later success, failure, contradiction, context shift, and resource cost. Reopen a consolidated item when new evidence conflicts with it. Never make consolidation irreversible.

## 4. One mechanism, multiple learning signals

The common operator can accept several signals:
1. **Instruction:** explicit teaching or correction.
2. **Observation:** facts and events supplied by a user or environment.
3. **Problem-solving trace:** the system's own intermediate reasoning and actions.
4. **Outcome feedback:** success, failure, correction, or external evaluation.
5. **Prediction mismatch:** an expected result differs from an observed result.
6. **Analogy:** a candidate structural mapping from a known case to a new case.

Each signal carries reliability and context metadata. User assertion, direct observation, deduction, and speculation must not be treated as equivalent evidence.

## 5. Concept formation: relational abstraction

Concept formation should not start from a fixed encyclopedic ontology. The system should be able to propose concepts from repeated structured experience.

Proposed bounded procedure:
1. Collect episodes containing entities, attributes, events, and relations.
2. Align candidate participants and relation roles across episodes.
3. Identify recurring relational structure and variable features.
4. Propose a generalized description with explicit scope.
5. Search for positive examples, negative examples, and near-miss counterexamples.
6. Split a concept when one definition incorrectly merges distinct cases.
7. Merge concepts only when their distinctions are unsupported or redundant.
8. Retain the source episodes and a record of why the abstraction was formed.

A concept is not merely a cluster of similar words. It must support prediction, explanation, classification, or transfer to a new case.

### Relational abstraction example
Given:
- A key opens a lock.
- A password opens an account.
- A badge opens a secure door.

A candidate abstraction might be "credential grants authorized access to a protected resource." It must also preserve differences: physical key, memorized secret, and identity token are not interchangeable. The general relation should not erase the mechanism or scope.

## 6. Discovering untaught relationships

Use a hypothesis queue rather than asserting every association:
- shared participant;
- repeated event sequence;
- recurring causal ordering;
- common functional role;
- mutual constraint;
- contrastive or inverse relation;
- repeated substructure across episodes.

For each candidate relationship, store:
- supporting episodes;
- counterexamples and missing cases;
- context and temporal scope;
- alternative explanations;
- confidence/status;
- a testable prediction.

A relationship is promoted only when its evidence and scope are adequate. Correlation or co-occurrence alone must not be labelled causation.

## 7. Developing new reasoning methods

The developmental layer may propose new methods by:
- composing existing primitive operations;
- reordering operations based on observed cost or success;
- decomposing a problem into reusable subproblems;
- introducing a new intermediate representation in the restricted DSL;
- creating a new stopping or clarification condition;
- abstracting a recurring successful trace.

A new method must be represented as a candidate program or strategy in a restricted language. It cannot introduce arbitrary host-code, change the trusted evaluator, or bypass resource controls.

Promotion requires:
- static type and effect checks;
- bounded execution;
- replay on source episodes;
- adversarial counterexamples;
- held-out transfer;
- regression checks;
- measurable benefit or a clearly documented new capability.

## 8. Avoiding catastrophic over-generalization

Generalization is useful and dangerous. Gaifia must preserve both:
- **episode memory:** what happened in a particular context;
- **schema/concept memory:** what appears to generalize across episodes.

Do not replace detailed episodes with a single generalized record. Use scope qualifiers, exceptions, competing hypotheses, and counterexamples. Strong prior concepts must remain revisable.

## 9. Resource-bounded implementation strategy

Do not run all abstraction and synthesis searches after every interaction. Use:
- cheap online updates for explicit facts and corrections;
- small bounded candidate generation during active work;
- deferred consolidation for expensive comparisons;
- relevance- and novelty-triggered replay;
- hard limits on candidate count, depth, memory, and elapsed time;
- a queue for unresolved hypotheses.

A system that cannot finish a search must preserve its partial state and report that the candidate remains unresolved.

## 10. Research basis and limitations

This proposal synthesizes, rather than copies, several lines of work:
- Cognitive architectures and multi-level learning: Taatgen, *Cognitive Architectures: Innate or Learned?* (2017), https://cdn.aaai.org/ocs/15950/15950-69931-1-PB.pdf
- Multiple learning modes and their interaction: Choi & Ohlsson (2011), https://escholarship.org/uc/item/65k2f4jc
- Long-term symbolic learning and its limits: Kennedy & Trafton (2007), https://doi.org/10.1016/j.cogsys.2007.06.005
- Concept learning from commonalities and distinctions: Zeithamova et al. (2019), https://pmc.ncbi.nlm.nih.gov/articles/PMC6794919/
- Abstraction and analogy limitations: Mitchell (2021), https://doi.org/10.1111/nyas.14619
- Relational abstraction as an inductive bias: Webb et al. (2024), https://doi.org/10.1016/j.tics.2024.04.001
- Schema construction, consolidation, and the risk of false generalization: van Kesteren & Meeter (2020), https://www.nature.com/articles/s41539-020-0064-y

These sources do not establish that a compact non-neural system will achieve human-like concept formation. The proposed mechanism is a falsifiable engineering hypothesis.

## 11. Open questions

- What minimal shared episode schema is sufficient across all learning targets?
- Which abstraction operations are general-purpose, and which require domain-specific bias?
- How should evidence thresholds adapt to risk and task type?
- How can concept splitting/merging remain computationally bounded?
- How should a system detect context changes without over-fragmenting memory?
- Can meta-procedures improve transfer without overfitting to benchmark families?

## 12. Acceptance tests to add

- One episode can produce candidates in more than one knowledge class without conflating them.
- Explicit corrections revise the appropriate scope while preserving unrelated knowledge.
- Generalized concepts retain source episodes and counterexamples.
- A candidate relation predicts a held-out case or remains explicitly provisional.
- A procedure learned from a trace transfers beyond the source examples.
- A learned strategy-selection policy outperforms or matches the baseline on held-out tasks.
- Consolidation can be reversed when later evidence invalidates its support.
- Every expensive search stops within its declared budget.
