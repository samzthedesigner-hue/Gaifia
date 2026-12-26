# Discovery, Abstraction, and Adaptive Computation

**Status:** Research-derived technical proposal; not implemented  
**Date:** 2026-12-26

## 1. Research conclusion

Gaifia should not rely on one magic discovery algorithm. The defensible direction is a bounded cycle of relational comparison, hypothesis construction, discriminating tests, and resource-aware selection.

The same representational substrate can support several discovery tasks, but search operators differ:
- relational alignment proposes common structure;
- version-space refinement narrows concept definitions using positive and negative cases;
- inductive logic programming proposes reusable relational rules;
- causal hypothesis testing distinguishes causal candidates from mere co-occurrence;
- program synthesis proposes new procedures;
- metareasoning decides which search is worth running next.

No cited method solves open-ended concept discovery in general. Abstraction and analogy remain difficult research problems. Gaifia must treat every proposed discovery as a testable hypothesis, not a revelation.

## 2. Candidate discovery substrate

Use a typed, attributed relational graph, not a plain word co-occurrence graph.

Node types may include entity, event, state, concept, proposition, goal, procedure, observation, source episode, evidence item, context, time interval, and environment.

Edges are typed relations with argument roles, direction, scope, and provenance. Higher-order relations are allowed: a relation can itself participate in another relation (for example, causes, enables, prevents, requires, contradicts, or is-an-example-of).

Every observation remains separate from an inferred generalization. This avoids turning repeated mentions into facts.

## 3. Concept discovery from experience

### 3.1 Relational comparison

For selected pairs or small groups of episodes:
1. Align entities by type, role, and relational neighborhood.
2. Identify structurally consistent correspondences.
3. Separate invariant relations from surface details.
4. Generate a candidate schema with variables for changing participants.
5. Record differences and exceptions instead of discarding them.
6. Test the schema on examples not used to construct it.

Structure-mapping research supports comparing connected relational structures rather than matching isolated attributes. Relational learning experiments also indicate that the way relations are connected affects learnability; simple schema refinement is not enough in every case. Gaifia should permit schema elaboration—adding roles and relations when examples demand it—while bounding alignment search.

### 3.2 Version-space boundaries

For a concept with positive and negative examples, maintain a bounded set or compact boundary of definitions consistent with the evidence:
- the most specific viable description;
- the most general viable description;
- unresolved dimensions and alternative definitions.

New examples shrink, expand, split, or invalidate the candidate region. If no candidate remains, do not force a fit: consider noisy evidence, hidden context, a bad representation, or multiple concepts.

Version spaces are useful for transparent concept-boundary management, but their hypothesis spaces can become large. Use a restricted description language, anti-unification, and explicit candidate limits.

### 3.3 Concept formation operations

- **Anti-unification:** find the least general generalization of structured terms by replacing differing subterms with variables.
- **Role alignment:** align participants by their place in a relation network, not by name alone.
- **Schema elaboration:** add a relation or role when recurring examples require more structure.
- **Discrimination:** search for the smallest feature or relation that separates a positive case from a near miss.
- **Specialization:** add a condition to exclude counterexamples.
- **Splitting:** create separate concepts when one description conflates stable subfamilies.
- **Merging:** merge only when the distinction has no supported predictive or explanatory value.

These are candidate operators. Their order and cost should be benchmarked, not assumed optimal.

### 3.4 Example

Episodes:
- A key opens a lock.
- A password opens an account.
- A badge opens a secure door.

A relational schema candidate is: credential(x) AND grants_access(x, protected_resource).

The abstraction preserves the functional relation while retaining mechanism-specific properties. A physical key, memorized password, and identity badge should not be collapsed into one identical object type. A held-out example such as a one-time access token tests whether the functional abstraction transfers.

## 4. Discovering previously untaught relationships

Candidate generation may use:
- repeated relational paths across episodes;
- shared roles in different events;
- temporal ordering;
- functional dependencies;
- constraints and mutual exclusions;
- inverse or complementary relations;
- structural analogies across domains;
- recurring precondition/result patterns in successful procedures.

For each candidate relation store its typed signature and direction, supporting episodes, contradicting and missing cases, contexts and time scope, alternative explanations, discriminating predictions, derivation path, and computational cost.

### 4.1 Association is not causation

Co-occurrence and temporal precedence can nominate a causal hypothesis, but cannot establish it alone. Causal promotion requires stronger evidence such as interventions, controlled comparisons, mechanism constraints, or explicit causal assumptions. If the system has only observational evidence, it must label the relation as association, temporal dependency, or a provisional causal hypothesis.

### 4.2 Search control

Do not enumerate every possible relation over every node. Generate candidates only from recent prediction errors, repeated but unexplained patterns, user questions or explicit goals, high-value unresolved contradictions, and structural analogies with promising role alignment.

Use bounded path lengths, relation arity, candidate count, and episode windows. Record unexplored search space so absence of a discovered relation is not mistaken for proof that none exists.

## 5. Developing new reasoning procedures

A new reasoning method is a candidate program over a restricted set of typed operations—not arbitrary self-written host code.

Candidate source traces may be successful multi-step problem solutions, repeated corrections that reveal a missing operation, two procedures that work when composed, a strategy that saves work on a recurring task family, or a failed method whose failure condition can be isolated.

### Procedure induction pipeline

1. Segment traces into typed state transitions.
2. Find repeated substructures and invariant preconditions.
3. Abstract changing values into typed variables.
4. Generate one or more restricted DSL programs.
5. Check types, effects, termination bounds, and resource declarations.
6. Replay source traces.
7. Generate counterexamples and boundary cases.
8. Test on held-out tasks and shifted contexts.
9. Compare with primitive baseline and simpler candidate procedures.
10. Promote only if correctness and transfer are adequate; preserve version and rollback.

A candidate that merely memorizes input/output pairs is not a learned reasoning method. Require compositional structure and successful application to unseen values or task instances.

## 6. Metareasoning: choosing what to think about

The scheduler should select not only an answer-producing operation but also the next computation.

For each available computation estimate:
- probability it changes the current decision;
- expected improvement in answer quality or confidence;
- expected reduction in unresolved uncertainty;
- CPU/time/memory cost;
- risk of introducing unsupported assumptions;
- remaining task budget.

A practical first policy is a transparent priority heuristic: expected decision value divided by estimated cost, subject to hard safety and resource constraints. Do not claim this heuristic is optimal. A later prototype can compare it with fixed priority, round-robin, and exhaustive baselines.

Candidate meta-actions include asking for clarification, inspecting a supporting episode, searching for a counterexample, running deduction, attempting analogy, inducing a concept, testing a causal hypothesis, synthesizing or replaying a procedure, and stopping with uncertainty.

The value of a computation depends on whether its result can alter the action or answer. Repeatedly proving irrelevant details is waste, even if each proof is valid.

## 7. Internal reorganization for efficiency

The system may reorganize learned knowledge without changing its meaning:
- create indexes for frequently used relation signatures;
- cache validated intermediate results with dependency/version keys;
- compress repeated trace patterns into procedures;
- create concept hierarchies where subsumption is demonstrated;
- archive low-utility details while retaining recoverable provenance;
- split overloaded concepts that cause repeated exceptions;
- remove invalid derived facts after premise retraction.

Every optimization must preserve semantics. Run equivalence/regression tests before and after reorganization. Cache invalidation must follow dependency versions. Do not merge beliefs merely because doing so reduces storage.

## 8. Incremental adaptation and context shift

A concept may change because the world changed, the context changed, or the old concept was wrong. Track context explicitly.

Monitor new counterexamples, declining prediction accuracy, changing relation frequencies, context-conditioned disagreement, and repeated exception accumulation.

When a shift is suspected:
1. retain the old concept and its context;
2. test whether the new examples form a separate context;
3. compare a single evolving concept against context-specific alternatives;
4. split or revise only with evidence;
5. retain the ability to reactivate an older context model.

This addresses stability versus plasticity without assuming that every new example should overwrite the old model.

## 9. Resource-bounded execution

Each discovery task receives a budget vector: maximum candidate hypotheses, graph/path depth, alignment operations, DSL program size, replay and counterexample tests, wall-clock time, and temporary memory.

Use anytime behavior where possible: return the best validated candidate so far with its status and unresolved alternatives. On budget exhaustion, preserve partial search state and return INCOMPLETE, not a false negative.

Use cheap operations online and expensive abstraction/synthesis during idle or explicitly requested consolidation. Candidate prioritization must be measurable and replaceable.

## 10. Proposed shared control loop

goal or prediction error -> select relevant episodes -> generate bounded candidate structures -> align/generalize/discriminate -> rank hypotheses by evidence and test value -> run cheapest discriminating test -> update candidate status and dependencies -> consolidate, defer, reject, or ask -> monitor future transfer and counterexamples.

This loop coordinates discovery but does not replace specialized algorithms for parsing, deduction, induction, causal inference, or program synthesis.

## 11. Research foundations and limitations

- Mitchell (2021), review of abstraction and analogy; emphasizes that human-like abstraction remains unsolved: https://doi.org/10.1111/nyas.14619
- Gentner (1983), structure-mapping theory of analogy: https://doi.org/10.1016/S0364-0213(83)80009-3
- Corral & Jones (2014), relational structure and relational category learning: https://doi.org/10.1016/j.cognition.2014.04.007
- Kemp et al. (2010), probabilistic theory formation and learning systems of related concepts: https://doi.org/10.1016/j.cognition.2009.09.003
- Version-space and grounded symbolic concept learning: https://pmc.ncbi.nlm.nih.gov/articles/PMC7806012/
- Zhang et al. (2024), ILP review; highlights search-space and noise sensitivity: https://doi.org/10.1109/TNNLS.2023.3246980
- Gao et al. (2024), first-order rule learning and trade-offs in symbolic versus differentiable approaches: https://doi.org/10.1016/j.artint.2024.104108
- Martínez-Plumed et al. (2015), incremental knowledge acquisition with forgetting: https://doi.org/10.1177/1059712315608675
- Russell & Wefald (1991), principles of metareasoning: https://doi.org/10.1016/0004-3702(91)90015-C
- Lieder & Griffiths (2019), meta-reasoning and meta-learning under limited computation: https://doi.org/10.1016/j.cobeha.2019.01.005
- Resource-rational analysis, formalizing accuracy/computation trade-offs: https://doi.org/10.1111/tops.12142

These foundations motivate design choices; they do not prove the proposed integrated system will work.

## 12. Acceptance tests

### T17 — Concept induction and discrimination
Given structured positive examples, negative examples, and near misses, induce a concept definition, preserve alternatives, and classify held-out cases. Fail if it memorizes examples or hides counterexamples.

### T18 — Relational analogy transfer
Present two structurally analogous episodes with different surface entities. Require explicit role mapping, identify non-matching details, and test one projected inference on a held-out target. Fail if transfer relies only on shared words or superficial attributes.

### T19 — Novel relation discovery
Provide episodes where a latent relation can be hypothesized. Require evidence, scope, alternatives, and a discriminating prediction. Add a counterexample and verify revision. Association must not be promoted to causation without causal evidence.

### T20 — Procedure invention
Provide repeated successful traces and a counterexample to an overgeneralized candidate. Require a restricted DSL method that transfers to held-out inputs and is rejected when unsafe or over-budget.

### T21 — Metareasoning efficiency
Compare learned or heuristic compute selection with fixed-order and round-robin baselines under equal budgets. Measure answer quality, decision changes, compute cost, and abstention calibration. Require repeatable benefit before claiming improvement.

### T22 — Semantics-preserving reorganization
Reindex, cache, compress, split, or archive a knowledge store. Compare answers, derivations, and dependency behavior before and after. Any unexplained semantic change fails.

### T23 — Context shift
Train on one context, introduce a changed context and then restore the original. Verify context-specific adaptation without destructive overwriting or false merging.

### T24 — Budgeted discovery
Force exhaustion at different points in candidate generation, alignment, and synthesis. Verify bounded termination, resumable partial state, and explicit incomplete status rather than an unsupported negative conclusion.

## 13. Implementation order

1. Add typed relation signatures and higher-order relation records to P0 schema.
2. Implement anti-unification and deterministic structural comparison over small terms.
3. Add positive/negative example storage and a tiny bounded version-space learner.
4. Add candidate-relation generation from repeated relational paths.
5. Add a restricted procedure DSL only after P0 execution and validation are stable.
6. Add metareasoning instrumentation before learning scheduler policies.
7. Add context-shift and semantics-preserving reorganization tests.
8. Benchmark every stage on CPU and cap candidate growth before integration.

Do not implement a general-purpose analogical engine, causal discovery engine, or unrestricted program synthesizer as the first prototype.
