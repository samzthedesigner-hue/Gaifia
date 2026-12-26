# P0 Technical Design Research — Meaning, Belief, and Inference Kernel

**Date:** 2026-12-26  
**Status:** Proposed technical specification for review; not implemented.  
**Purpose:** Define the smallest testable core before choosing an implementation language or writing the AI.

## 1. Decision summary

The first prototype should not attempt open-domain conversation. It should prove that Gaifia can represent meaning, reason over it, explain its conclusions, handle revision, and stop safely under resource limits.

Recommended P0 foundation:

1. **Typed relational terms** as the canonical reasoning representation.
2. **Event/proposition structures** for richer sentence meaning; do not force every statement into a simple subject-predicate-object triple.
3. **Unification** for matching variables and structured terms.
4. **A small positive rule engine** with bounded forward/backward reasoning.
5. **Justification/dependency records** so derived beliefs can be retracted or recomputed when premises change.
6. **Incremental evaluation** so a new fact does not require rebuilding all prior inferences.
7. **Explicit resource budgets** and reproducible traces.
8. **No natural-language understanding claim in P0**; structured inputs are used to isolate reasoning correctness.

This is a proposal for a minimal research kernel, not a final claim about the best possible architecture.

## 2. Representation: use a typed relational/event model

### 2.1 Why not a plain triple-only graph?
A triple such as `(John, gave, Mary)` loses important distinctions unless additional structure is added: event identity, object, time, tense, negation, modality, quantifier scope, source, and context. A sentence can also contain multiple predicates sharing an entity, and some semantic relations are not naturally a single binary edge.

AMR research demonstrates the usefulness of graph-structured sentence meaning, but AMR itself has documented scope limits (for example, the original formalism does not encode quantifiers, tense, or modality). Extensions such as UMR address some document-level and scope phenomena.

**Recommendation:** use a typed event/proposition representation inspired by semantic-role and meaning-representation research, but define Gaifia's own explicit fields for quantification, polarity, modality, temporal scope, context, and provenance.

Example:

```text
EVENT e17
  TYPE: GIVING
  AGENT: John
  RECIPIENT: Mary
  THEME: book_1
  TIME: past
  POLARITY: positive
  SOURCE: user_teaching_04
```

The event is linked to a proposition asserting that the event occurred. The representation should preserve the distinction between the sentence's linguistic form and the system's belief about whether it is true.

### 2.2 Typed terms
Initial term constructors:
- `Constant(type, id)`
- `Variable(type, id)`
- `Compound(type, functor, arguments)`
- `Event(id, predicate, role-map, temporal/context fields)`
- `Proposition(id, content, polarity, modality, quantifier, scope)`

Every term has a stable identity and type. Type constraints reduce invalid matches and help prune search.

### 2.3 Belief record
A belief is not just a graph edge. It records:
- proposition identifier;
- source and evidence;
- context and scope;
- support status (candidate, supported, disputed, retracted);
- uncertainty/evidence metadata;
- derivation/assumption dependencies;
- version and timestamp.

Do not force a single universal numeric confidence formula before the evidence model is chosen. P0 can use categorical evidence states and explicit provenance; probabilistic or NARS-like truth-value semantics can be compared in a later decision.

## 3. Inference core

### 3.1 Unification
Unification finds a substitution that makes two structured terms identical, subject to type constraints. P0 must implement and test:
- constant equality;
- variable binding;
- repeated-variable consistency;
- compound-term recursion;
- type mismatch rejection;
- occurs check to prevent cyclic substitutions;
- deterministic failure explanations.

Unification is a general operation, not an intelligence claim. It is the matching foundation for logic rules and procedure parameters.

### 3.2 Initial rule language
Use a deliberately restricted Horn-clause/Datalog-like rule form for P0:

`head(X, ...) :- body_1(...), body_2(...), ...`

Initial constraints:
- finite, typed terms;
- no arbitrary host-language execution;
- no function symbols that can create unbounded terms in recursive rules;
- every head variable must occur in the body;
- no unrestricted negation in the first inference kernel;
- rule count, join count, depth, and generated-fact count are budgeted.

Example:
```text
animal(X) :- bird(X).
animal(X) :- mammal(X).
```

If the system has `bird(robin_1)`, it may derive `animal(robin_1)` with a proof record pointing to the rule and premise.

### 3.3 Forward and goal-directed reasoning
P0 should compare:
- **Forward chaining:** derive consequences from newly added facts.
- **Goal-directed/backward chaining:** work backward from a question to relevant rules and premises.

Do not compute the entire closure by default. Use goal-directed reasoning for interactive questions and incremental forward propagation for a small affected region when new facts arrive. Benchmark both on the same fixtures.

### 3.4 Incremental evaluation
Semi-naive evaluation avoids recomputing joins over facts that have not changed. This is relevant when knowledge is taught in small increments.

**Proposal:** maintain a delta set of newly added facts and evaluate only rule instances affected by those deltas. If a premise is retracted, use dependency records to invalidate affected conclusions and recompute only the impacted region.

Negation and non-monotonic rules complicate incremental maintenance; keep them outside P0 until belief-revision semantics are explicit.

## 4. Belief revision and truth maintenance

A new statement must not silently overwrite an old one. The system needs to know which conclusions depended on which assumptions and evidence.

Truth-maintenance research provides a foundation for recording justifications and revising beliefs when assumptions change. Assumption-based TMS work specifically explores multiple assumption sets and inconsistent information.

P0 proposal:
- Every derived fact stores its rule ID and premise IDs.
- Every inferred conclusion has a dependency edge to its premises.
- Retracting a premise marks dependent conclusions invalid or pending recomputation.
- Direct user assertions and derived conclusions remain distinguishable.
- Conflicts are represented explicitly; the system does not arbitrarily choose a winner.
- Revisions are versioned and auditable.

P0 does not yet need a full assumption-based TMS. Start with a dependency-directed justification graph and evaluate whether it is sufficient for simple contradictions and retractions.

Sources:
- https://www.sciencedirect.com/science/article/pii/0004370279900080
- https://www.sciencedirect.com/science/article/pii/0004370286900809

## 5. Matching and production-system performance

The Rete algorithm is a classic method for matching many rule patterns against many working-memory objects. It trades memory for reduced repeated matching. Its memory structures can grow substantially, and deletion/retraction has costs.

**Decision:** do not implement Rete in P0. Begin with simple indexed joins and measure. Add Rete or another discrimination network only if benchmarks show repeated matching is a bottleneck and memory remains acceptable.

Sources:
- https://www.sciencedirect.com/science/article/abs/pii/0004370282900200
- https://cdn.aaai.org/AAAI/1987/AAAI87-008.pdf

## 6. Reasoning budget and scheduler contract

Each task receives a budget object:
- maximum inference steps;
- maximum rule firings;
- maximum search depth;
- maximum candidate hypotheses;
- maximum generated facts;
- memory ceiling;
- wall-clock deadline;
- cancellation flag.

Every operation returns one of:
- `SUPPORTED(result, proof)`
- `CANDIDATE(result, evidence, uncertainty)`
- `UNKNOWN(missing_information)`
- `CONFLICT(conflicting_beliefs)`
- `BUDGET_EXHAUSTED(partial_state, exhausted_limit)`
- `INVALID(input_or_rule, reason)`

P0's scheduler is intentionally simple and deterministic. More adaptive priority policies can be compared later. Do not introduce a complex learned scheduler before there is evidence about task cost and utility.

## 7. Minimum P0 acceptance suite

1. **Term equality:** equal constants unify; different constants fail.
2. **Variable binding:** variable binds to a compatible constant.
3. **Repeated variable:** `same(X, X)` rejects `same(a, b)` when a and b differ.
4. **Compound unification:** nested terms unify recursively.
5. **Type safety:** incompatible types fail.
6. **Occurs check:** cyclic substitution is rejected.
7. **One-rule deduction:** a supported premise triggers a derived conclusion.
8. **Multi-hop deduction:** a conclusion is derived through two rules.
9. **Proof provenance:** every derived result lists all premises and rule IDs.
10. **No-premise refusal:** the engine does not invent a conclusion when no proof or supported hypothesis exists.
11. **Retraction:** retracting a premise invalidates dependent derived conclusions.
12. **Contradiction:** opposing propositions coexist as a conflict; neither silently deletes the other.
13. **Incremental update:** adding a new fact only recomputes the affected region and yields the same result as a clean recomputation.
14. **Budget stop:** a deliberately expansive rule set stops at the configured limit.
15. **Determinism:** same facts, rules, and budget produce the same trace/result.

## 8. Benchmark design

Run two classes of benchmark:
- **Correctness fixtures:** small, hand-audited cases with exact expected proofs.
- **Scaling fixtures:** generated families varying fact count, rule count, join width, graph degree, and update/retraction rate.

Record:
- wall-clock time;
- CPU time if available;
- peak resident memory;
- number of unifications;
- rule firings;
- candidate facts;
- proof size;
- affected facts recomputed after updates;
- termination reason.

Use the same fixtures for forward, backward, and incremental strategies. GitHub-hosted runners provide repeatability for relative comparisons; local laptop and Android measurements remain separate.

## 9. What P0 does not solve

- English parsing or open-domain dialogue.
- Induction from noisy natural-language examples.
- Abduction with calibrated confidence.
- General program synthesis.
- Causal understanding of the physical world.
- Broad knowledge acquisition.
- Frontier-model-level language fluency or general intelligence.

P0 only establishes whether the symbolic substrate is correct, explainable, incremental, and resource-bounded. That is a necessary foundation, not sufficient intelligence.

## 10. Research sources and caveats

- Doyle's Truth Maintenance System explains belief justifications and revision: https://www.sciencedirect.com/science/article/pii/0004370279900080
- de Kleer's assumption-based TMS explores assumption sets and inconsistent information: https://www.sciencedirect.com/science/article/pii/0004370286900809
- Forgy's Rete paper describes efficient many-pattern/many-object matching: https://www.sciencedirect.com/science/article/abs/pii/0004370282900200
- Cambridge's logic-programming chapter covers unification and computation as deduction: https://www.cambridge.org/core/books/abs/concepts-in-programming-languages/logic-programming-paradigm-and-prolog/27FA96C4E6501C87BCFEDABE443DB550
- Berkeley's Datalog lecture explains semi-naive evaluation: https://inst.eecs.berkeley.edu/~cs294-260/sp24/2024-02-05-datalog
- The AMR literature illustrates both graph-based semantic representation and the need to handle limitations such as quantifier, tense, and modality scope: https://jflanigan.github.io/flanigan%2Betal.acl2014.pdf
