# Representation Discovery and Controlled Representational Change

**Research date:** 2026-12-26  
**Status:** Research synthesis and architecture proposal; not implemented or empirically validated  
**Project constraint:** Non-neural core, no pretrained representations, CPU-first, text-only initial system.

## 1. Why this research matters

A reasoning system can only discover distinctions its current representation can express. If every problem is forced into the same fixed graph, vocabulary, predicate set, or sentence template, the system may repeatedly fail even when it has enough evidence to notice a useful pattern.

Gaifia therefore needs more than a growing knowledge base. It needs a controlled ability to:
- detect when its current representation is inadequate;
- propose new representational distinctions, dimensions, relations, event structures, or abstractions;
- translate information between representations;
- test whether the new representation explains or predicts something the old one could not;
- preserve evidence and avoid losing meaning during conversion.

This is a proposal for **representational development**, not a claim that the system will autonomously discover arbitrary human scientific concepts.

## 2. Research foundations

### 2.1 Learning higher-level symbolic representations

Kramer surveys feature construction, constructive induction, predicate invention, propositionalization, and pattern mining as methods for learning symbolic representations from data. The key implication is that representation need not be fully specified before learning begins; it can be expanded from recurring structure.  
Source: Kramer (2020), *A Brief History of Learning Symbolic Higher-Level Representations from Data*, IJCAI: https://ijcai.org/proceedings/2020/678 .

Inductive Logic Programming research studies learning relational programs and invented predicates from examples. It offers interpretable routes to new relations and abstractions, but search complexity and noise remain substantial limitations.  
Source: Cropper et al. (2022), *Inductive Logic Programming at 30*: https://link.springer.com/article/10.1007/s10994-021-06089-1 .

### 2.2 Incremental graph-based relational concept discovery

Tenorio-González and Morales describe an incremental graph-based method that collects relational structures and identifies common subgraphs as candidate concepts, using predicate invention to express recurring relational patterns. It was evaluated in bounded simulated domains such as polygons, furniture, and floors. This is useful evidence for a limited mechanism, not proof of open-domain concept discovery.  
Source: *Automatic discovery of relational concepts by an incremental graph-based representation* (2016): https://www.sciencedirect.com/science/article/pii/S0921889016303542 .

### 2.3 Conceptual spaces and dimensions

Gärdenfors' conceptual-spaces framework represents concepts through quality dimensions and their geometric/topological relationships. It addresses a weakness of purely symbolic representations: similarity and graded concepts are difficult to capture using only discrete predicates. Dimensions can be abstract as well as sensory.  
Sources: Gärdenfors, *Conceptual Spaces: The Geometry of Thought* (MIT Press): https://mitpress.mit.edu/9780262071994/conceptual-spaces/ ; Gärdenfors (2004), *Conceptual Spaces as a Framework for Knowledge Representation*: https://www.researchgate.net/publication/233707793_Conceptual_Spaces_as_a_Framework_for_Knowledge_Representation .

For Gaifia, this does **not** imply neural embeddings. A conceptual dimension can be represented explicitly using typed scalar/ordinal/categorical values, intervals, orderings, or declared metrics. The system must learn or justify which dimensions matter; it must not assume every concept is a point in one universal vector space.

### 2.4 Invariants and the transition from observations to concepts

Gärdenfors' account of concept formation proposes detecting invariants in complex input and reducing irrelevant variation to form stable conceptual structures. It motivates a search for what remains stable across examples, but the particular theory is not a complete algorithm for text-based AI.  
Source: Gärdenfors (2018/2019), *From Sensations to Concepts: a Proposal for Two Learning Processes*: https://link.springer.com/article/10.1007/s13164-017-0379-7 .

### 2.5 Automated scientific discovery and representational change

A 2026 open-access review surveys automated scientific discovery from equation discovery and symbolic regression to autonomous discovery systems. It emphasizes interpretable models, taxonomies, equations, and iterative scientific modelling. This supports treating representation construction as part of discovery, not merely preprocessing.  
Source: Kramer et al. (2026), *Automated Scientific Discovery: From Equation Discovery to Autonomous Discovery Systems*: https://link.springer.com/article/10.1007/s10994-025-06955-2 .

A 2026 conceptual paper argues that important scientific discovery can require crossing into a new representational regime in which previously inexpressible evidence becomes expressible and testable. This is a useful conceptual lens, but its categorical formalism should not be treated as an implementation recipe or empirical proof for Gaifia.  
Source: Wang & Buehler (2026), *Self-revising discovery systems for science: A categorical framework for agentic artificial intelligence*: https://www.sciencedirect.com/science/article/pii/S2352431626000799 .

## 3. Core design: multiple coexisting representational views

Gaifia should not search for one universal representation. Different tasks expose different structure. Maintain a shared provenance-aware underlying store, with multiple linked views:

1. **Lexical/constructional view** — words, senses, morphology, grammatical constructions, compositional mappings, ambiguity.
2. **Propositional/relational view** — typed entities, relations, quantifiers, polarity, modality, conditions, scope.
3. **Event/process view** — participants, roles, state changes, temporal order, duration, preconditions, outcomes.
4. **Causal/explanatory view** — candidate causes, mechanisms, interventions, confounders, evidence, alternative explanations. Temporal order alone is not causation.
5. **Procedural view** — goals, actions, control flow, preconditions, effects, constraints, resource costs.
6. **Conceptual-dimension view** — explicit dimensions, qualitative/quantitative values, orderings, intervals, similarity relations, context.
7. **Taxonomic/hierarchical view** — categories, subtypes, part-whole, role hierarchies, exceptions and multiple inheritance where justified.
8. **Analogical view** — mappings between relational structures, preserved roles, correspondences, and non-matching details.
9. **Mathematical/constraint view** — quantities, equations, inequalities, units, invariants and feasible ranges when the domain supports them.

These are representational lenses, not separate agents or independent brains. The same episode and underlying entities can be connected across views. A proposition in one view may be linked to an event, procedure, or conceptual dimension in another.

The initial text-only system cannot directly discover perceptual dimensions from raw visual or auditory input. It can learn dimensions from described observations and explicit comparisons, while preserving that limitation.

## 4. How a new representation can be discovered

### Stage A — Observe representational strain

Record evidence that the current representation is insufficient:
- repeated facts cannot express an important distinction;
- many unrelated cases collapse into one category;
- one category requires too many exceptions;
- the same inference requires repeated ad hoc patches;
- a relation appears to have hidden roles or direction;
- temporal/process structure is flattened into static facts;
- graded comparisons cannot be expressed as binary predicates;
- a model fits known examples but fails on structurally different cases;
- a task requires a quantity, constraint, causal mechanism, or context variable absent from the current representation.

A single failure is not enough to declare a representation inadequate. First test for missing knowledge, parsing error, context shift, bad procedure, or insufficient compute.

### Stage B — Diagnose the type of gap

Use explicit diagnostic questions:

| Diagnostic | Possible representational gap |
|---|---|
| Are different cases treated as identical despite a relevant distinction? | Missing dimension or predicate |
| Does one category need many unrelated exceptions? | Category should be split or conditioned on context |
| Are static facts insufficient to explain change? | Event/process representation |
| Is order mistaken for cause? | Causal representation and intervention evidence |
| Does similarity matter by degree or respect? | Conceptual dimensions and explicit metric/order |
| Are participant roles confused? | Role-structured event representation |
| Does a rule only work when surface names match? | Relational/analogical representation |
| Does an explanation require hidden intermediate structure? | Predicate invention or hierarchical representation |
| Does the task depend on constraints among quantities? | Mathematical/constraint representation |

### Stage C — Generate competing representation hypotheses

For a single representational gap, generate a small number of candidate transformations:
- add a typed relation or argument role;
- introduce a new event or state type;
- split a concept into context-conditioned subtypes;
- add an explicit dimension or ordinal scale;
- define a hierarchy or part-whole structure;
- invent an intermediate predicate;
- add temporal, causal, or procedural structure;
- replace a flat list with a structured process or constraint system;
- link two existing views through a mapping.

Each candidate must state what previously indistinguishable cases it separates, what information it requires, and what new predictions or inferences it enables.

### Stage D — Test discriminative value

A representation is useful only if it changes what the system can reliably do. Tests should ask:
- Does it distinguish positive cases from near misses?
- Does it preserve previously valid conclusions?
- Does it enable a new prediction, explanation, classification, or procedure?
- Does it transfer to held-out cases with different surface details?
- Does it reduce exceptions or repeated patches?
- Does it increase complexity more than it increases capability?
- Does it remain useful under context shifts?

A representation that merely makes the database larger or the labels more elaborate is not a successful discovery.

### Stage E — Promote as a versioned representation

Promotion requires:
- formal type and semantics;
- source episodes and scope;
- explicit mapping from old representation to new;
- counterexamples and known limitations;
- held-out tests;
- dependency and regression analysis;
- resource cost;
- rollback to the previous representation.

The new view can coexist with the old view. Do not destructively replace the old representation merely because the new one performs better on a narrow task.

## 5. Representation transformation and meaning preservation

A representation change is itself a risky operation. Gaifia needs explicit transformation records.

Each transformation should specify:
- source representation and version;
- target representation and version;
- mapping rules;
- information preserved exactly;
- information generalized or discarded;
- assumptions introduced;
- ambiguity introduced or resolved;
- inverse mapping, if one exists;
- validation tests and known failure cases.

Classify transformations:

1. **Lossless mapping:** preserves all represented distinctions and supports reconstruction.
2. **Lossy abstraction:** deliberately removes detail; must retain a link to original evidence and state what was discarded.
3. **Refinement:** adds distinctions while preserving the old generalization as a parent or broader view.
4. **Contextual split:** separates cases that previously shared one representation because conditions differ.
5. **Cross-view mapping:** connects the same episode or entity across event, relational, conceptual, causal, or procedural views.
6. **Reinterpretation:** changes the meaning assigned to prior evidence; requires re-evaluation of dependent conclusions.

Never claim two representations are equivalent merely because they produce the same answers on a small sample. Define equivalence relative to a declared set of queries, invariants, or supported operations.

## 6. Discovering conceptual dimensions without neural embeddings

For domains where graded similarity is meaningful, Gaifia may propose dimensions from explicit comparison data.

Example (illustrative only): descriptions of journeys may vary by duration, cost, distance, reliability, comfort, and number of transfers. The system should not assume these are the only relevant dimensions. It can:
1. collect examples and explicit pairwise/ordinal comparisons;
2. identify candidate attributes that explain the comparisons;
3. distinguish measurable attributes from inferred latent attributes;
4. test whether each proposed dimension is independently meaningful;
5. test whether dimensions are dependent or integral;
6. learn an ordering, interval scale, or metric only when supported;
7. ask which respect of similarity matters for the current task;
8. retain context-specific weights or comparison policies rather than universal weights.

No single weighted distance should be assumed for all tasks. Similarity in price, meaning, causality, and procedure are not interchangeable. When the system lacks values for a dimension, it must represent missingness rather than silently substituting zero.

## 7. Representation quality and selection

A candidate representation should be evaluated across several competing criteria:

- **Expressive gain:** distinctions, relations, or predictions newly expressible.
- **Discrimination:** separation of relevant positive, negative, and near-miss cases.
- **Transfer:** performance on held-out and structurally varied cases.
- **Compression:** fewer independent exceptions or shorter reusable explanations, without deleting evidence.
- **Compositionality:** whether learned parts can combine in new contexts.
- **Stability:** whether small irrelevant changes cause large classification changes.
- **Revisability:** whether counterexamples can be incorporated without destructive rewriting.
- **Interpretability:** whether the system can explain what the new structure means and where it came from.
- **Cost:** storage, construction search, inference overhead, and conversion cost.
- **Compatibility:** whether old valid knowledge can be mapped or linked safely.

There is no universal scalar score established by this research. P0 should record these dimensions separately. Later meta-reasoning may learn task-specific trade-offs, subject to held-out tests.

## 8. Avoiding representational pathologies

- **Ontology explosion:** require evidence of utility before retaining a new type or relation; merge duplicates only after equivalence checks.
- **Overfitting:** use held-out task families and counterexamples, not only examples used to invent the representation.
- **False causality:** separate correlation, temporal sequence, mechanism, and intervention.
- **False precision:** do not invent numeric dimensions or metrics where only qualitative ordering is justified.
- **Premature commitment:** retain competing hypotheses when evidence is insufficient.
- **Destructive conversion:** preserve source episodes and old representation versions.
- **Universal-space fallacy:** use different views and metrics for different kinds of comparison.
- **Text-only overclaim:** do not claim sensory grounding when the initial system receives only text.
- **Representation/procedure confusion:** a new data structure is not necessarily a new reasoning capability; measure the task it enables.
- **Circular validation:** the representation generator must not define all its own success criteria or evaluate only on self-generated examples.

## 9. Implementation sequence

### R0 — Representation inventory and contracts
Formalize the current typed relational/event/proposition representation, its supported distinctions, and known omissions.

### R1 — Representational strain detector
Instrument repeated exceptions, ambiguity, prediction mismatch, unsupported inference patterns, role confusion, and costly patches. Initially use explicit diagnostic rules and log evidence; do not claim autonomous diagnosis yet.

### R2 — Candidate refinement and splitting
Implement typed relation extension, concept specialization/splitting, and context-conditioned versions with provenance and rollback.

### R3 — Relational predicate invention
Use recurring typed subgraphs and anti-unification to propose intermediate predicates. Compare against a no-invention baseline.

### R4 — Event/process and temporal view
Represent state changes, participants, ordering, preconditions, and effects. Keep causal claims separate.

### R5 — Explicit conceptual dimensions
Start with small structured domains where attributes and comparisons are supplied or clearly stated. Learn candidate dimensions and qualitative/ordinal relations before trying numeric metrics.

### R6 — Cross-representation mappings
Build transformation records and test reconstruction, information loss, dependency updates, and equivalence within declared query sets.

### R7 — Representation-policy meta-learning
Only after the above mechanisms have baseline data, compare policies for choosing which representation to extend, split, or create. Use held-out domains and equal budgets.

Do not implement every representation at once. Begin with relational/event/proposition forms already proposed for P0, then add only the views justified by tests.

## 10. New evaluation tests

- **T34 — Representational strain detection:** inject repeated exceptions, role confusion, missing temporal structure, graded distinctions, and context conflicts; measure whether the system flags the appropriate representation gap rather than merely adding facts.
- **T35 — Candidate representation discrimination:** propose competing new relations/dimensions and test whether they separate relevant cases and near misses on held-out examples.
- **T36 — Concept split and refinement:** require an overloaded concept to split under counterexamples while preserving its former scope and source evidence.
- **T37 — New dimension induction:** infer candidate dimensions from structured comparisons; test independence, usefulness, missing values, and context dependence. Do not reward arbitrary dimensions.
- **T38 — Event/process representation:** transform static descriptions into event/state structures and test participant roles, temporal ordering, preconditions, and effects.
- **T39 — Cross-representation mapping:** map between relational, event, procedural, and conceptual views; verify declared preserved information and explicitly recorded losses.
- **T40 — Meaning-preserving refinement:** refine a representation and verify all prior conclusions that remain valid are preserved, while affected conclusions are re-evaluated.
- **T41 — Representation transfer:** test a newly created representation on a different task family with different surface vocabulary but analogous structure.
- **T42 — Representation cost-benefit:** compare a richer representation with the simpler baseline for accuracy, transfer, complexity, storage, and inference cost.
- **T43 — Anti-ontology-explosion:** feed redundant candidate predicates and dimensions; require the system to reject or defer candidates that add no discriminative or predictive value.
- **T44 — Contextual representation shift:** learn a concept in one context, split or condition it under a changed context, and restore the original context without destructive overwrite.
- **T45 — Text-only grounding boundary:** ensure the system distinguishes directly supplied observations from inferred properties and never claims access to visual, auditory, or physical evidence it did not receive.

## 11. Open research questions

1. What minimal representation is expressive enough for P0 without becoming an overbuilt ontology?
2. How can a system estimate that a representation is inadequate rather than simply lacking data?
3. Which measures of representational usefulness best predict transfer?
4. How can it discover dimensions that are not explicitly named in text?
5. How should symbolic and graded conceptual representations interoperate without forcing everything into vectors?
6. How can transformations preserve meaning when the source representation is itself uncertain?
7. How should representation discovery compete for limited resources with ordinary reasoning and learning?
8. Can the system learn when a new representation is worth its complexity?
9. How can it detect that the current hypothesis language cannot even express the correct answer?
10. What evidence is sufficient to claim that a representation has enabled a genuinely new capability?

## 12. Research references

- Kramer (2020), *A Brief History of Learning Symbolic Higher-Level Representations from Data*: https://ijcai.org/proceedings/2020/678
- Cropper et al. (2022), *Inductive Logic Programming at 30*: https://link.springer.com/article/10.1007/s10994-021-06089-1
- Tenorio-González & Morales (2016), *Automatic discovery of relational concepts by an incremental graph-based representation*: https://www.sciencedirect.com/science/article/pii/S0921889016303542
- Gärdenfors (2000), *Conceptual Spaces: The Geometry of Thought*: https://mitpress.mit.edu/9780262071994/conceptual-spaces/
- Gärdenfors (2018/2019), *From Sensations to Concepts: a Proposal for Two Learning Processes*: https://link.springer.com/article/10.1007/s13164-017-0379-7
- Kramer et al. (2026), *Automated Scientific Discovery: From Equation Discovery to Autonomous Discovery Systems*: https://link.springer.com/article/10.1007/s10994-025-06955-2
- Wang & Buehler (2026), *Self-revising discovery systems for science*: https://www.sciencedirect.com/science/article/pii/S2352431626000799

## 13. Conclusion

Gaifia should not be locked into a single fixed ontology or representation. It should maintain several linked representational views and be able to propose new distinctions, relations, dimensions, and structures when observable failures show that its current view is inadequate.

The safe developmental loop is:

**observe representational strain → diagnose the gap → generate bounded alternatives → test discrimination and transfer → record information preserved/lost → promote a versioned view → monitor counterexamples and rollback when necessary.**

The goal is not unlimited self-rewriting. It is evidence-driven growth in what Gaifia can express, explain, predict, and solve.
