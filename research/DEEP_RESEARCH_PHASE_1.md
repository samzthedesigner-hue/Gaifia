# Deep Research Phase 1 — Language, Learning, and Self-Development

**Research date:** 2026-12-26  
**Status:** Literature synthesis and architecture decisions; no implementation or capability tests yet.  
**Purpose:** Move from a broad concept to an implementable design direction for Gaifia.

## Executive findings

1. **A non-neural system can have real learning mechanisms**, not just retrieval. Soar's chunking learns new productions from problem-solving; inductive logic programming (ILP) learns relational rules from examples and background knowledge; program synthesis can construct procedures against specifications and counterexamples.
2. **The most useful architecture is not a pure rule engine.** It should combine a small protected set of primitive operations with learned concepts, beliefs, task strategies, and restricted executable procedures. The system's own acquired procedures can grow and reorganize, while the trusted runtime remains stable.
3. **Resource-bounded reasoning is a first-class design requirement.** NARS is especially relevant because it explicitly considers finite resources, incomplete knowledge, uncertain conclusions, and adaptive control. Its ideas are worth studying, but Gaifia should not simply clone NARS.
4. **Language is the highest-risk subsystem.** Grammar induction and compositional semantics provide useful foundations, but broad natural-language coverage without neural models is not solved. We should build a staged language learner that starts with a small explicit interface grammar, learns lexical/constructional meanings from examples and corrections, preserves ambiguity, and expands only when tested.
5. **New reasoning procedures should be learned through a propose–test–counterexample–revise loop.** This draws on Soar chunking, ILP, and counterexample-guided inductive synthesis (CEGIS). A procedure is not promoted because it fits its training examples; it must survive held-out tests and regression checks.
6. **A literally empty system cannot understand arbitrary teaching language.** It must begin with a small innate computational substrate and a minimal interaction protocol. “Empty” should mean no preloaded domain knowledge or pretrained language model—not zero built-in operations.

## 1. Research evidence and what it actually supports

### 1.1 Soar: experience can become new procedure
Soar describes chunking as learning a new production from the results of subgoal problem solving. Its documentation states that chunks can compress many reasoning steps into one and transfer to similar, not-yet-seen situations. The same documentation explicitly discusses the risk of over-generality and correctness of learned rules.

**Design implication:** retain full reasoning episodes and derive candidate reusable procedures from successful traces. Store the conditions under which the procedure is valid. Compare the learned procedure against replaying the original reasoning to detect mismatches.

**Limitation:** chunking does not automatically produce broad intelligence. It learns within the architecture's representation and available primitive problem-solving mechanisms.

Sources:
- https://soar.eecs.umich.edu/soar_manual/04_ProceduralKnowledgeLearning/
- https://soar.eecs.umich.edu/soar_manual/02_TheSoarArchitecture/

### 1.2 NARS / OpenNARS: finite-resource reasoning and adaptive control
NARS frames intelligence around working and adapting with insufficient knowledge and resources. Its theory distinguishes finite, real-time, ampliative, and open-system requirements. The OpenNARS 4 project page describes a system composed of memory, an inference engine, channels, and a control mechanism; it also describes internal and overall experience buffers and global evaluators such as satisfaction, alertness, and busyness. The page explicitly notes that some proposed features are not yet fully implemented.

**Design implication:** use a scheduler that allocates a finite reasoning budget, tracks urgency/uncertainty, and can choose between answering, asking a question, investigating, or stopping. Keep evidence and uncertainty explicit.

**Limitation:** NARS uses its own formal language and logic. A formal reasoning system is not by itself a natural-language learner. OpenNARS 4's own project page identifies incomplete features, so we must not treat its architecture description as proof that all proposed capabilities are solved.

Sources:
- https://proceedings.mlr.press/v192/hammer22a.html
- https://bowen-xu.github.io/OpenNARS-4/
- https://cis.temple.edu/~pwang/Publication/NARS-22.pdf

### 1.3 Inductive Logic Programming: learn relations and rules, not weights
ILP learns logical programs/relations from examples and background knowledge. A recent review of ILP research highlights meta-level search, recursive program learning, predicate invention, and continuing limitations. A 2024 IJCAI paper demonstrates a method for building larger logical rules by joining smaller rules, while noting that learning large rules is a substantial challenge.

**Design implication:** investigate ILP-like rule induction as one learning mechanism. Start with a deliberately small hypothesis language and strong type/complexity constraints. Support invention of intermediate concepts/predicates only when tests justify them.

**Limitations:** search spaces can explode; noisy or sparse examples can produce brittle rules; the learner's language bias constrains what it can discover. ILP should be a bounded subsystem, not the whole AI.

Sources:
- https://link.springer.com/article/10.1007/s10994-021-06089-1
- https://pubmed.ncbi.nlm.nih.gov/37018093/
- https://www.ijcai.org/proceedings/2024/380

### 1.4 Program synthesis and CEGIS: develop procedures by counterexample
Program synthesis constructs a program satisfying a specification. Counterexample-guided inductive synthesis alternates between proposing a candidate and finding counterexamples that distinguish it from the required behavior.

**Design implication:** Gaifia's procedure-development mechanism should use a restricted domain-specific language (DSL), not arbitrary generated source code. It should generate a candidate, test known examples, seek or receive counterexamples, refine the candidate, and validate on held-out cases.

**Limitations:** the search can be combinatorial; finite examples do not prove correctness over all possible inputs; synthesis quality depends on the DSL and specification.

Sources:
- https://pmc.ncbi.nlm.nih.gov/articles/PMC5597726/
- https://jmlr.csail.mit.edu/papers/volume14/ahlgren13a/ahlgren13a.pdf

### 1.5 Compositional semantics and grammar induction: language can be learned in pieces, but coverage is hard
A 2023 review of compositionality in computational linguistics concludes that strict compositionality alone can limit broad semantic-parsing coverage, while compositional structure remains important for learning correct generalizations from limited data. A systematic review of unsupervised grammar induction reports that much computational work has used non-incremental, hierarchical grammar induction, while usage-based and incremental accounts may better align with some linguistic evidence.

**Design implication:** combine compositional structure with example-based construction learning. The language subsystem should not be a static keyword matcher or a rigid grammar-only parser. It should maintain multiple interpretations when necessary, learn new constructions from examples, and test them in new contexts.

**Limitations:** these reviews do not demonstrate that a small non-neural system can reach broad human-level English understanding. This remains a major research challenge.

Sources:
- https://www.annualreviews.org/content/journals/10.1146/annurev-linguistics-030521-044439
- https://www.cambridge.org/core/journals/natural-language-engineering/article/abs/systematic-review-of-unsupervised-approaches-to-grammar-induction/413BE0F463829B4C23DCB8EBD67B4DFF

### 1.6 Case-based reasoning: experience reuse is more than transcript search
The established CBR cycle is retrieve, reuse, revise, and retain. The literature also warns that many systems emphasize retrieval while revision/adaptation often remains human-driven.

**Design implication:** Gaifia must store structured episodes and outcomes, adapt a prior method to a new situation, verify the adaptation, and only then retain it as a reusable case or procedure. Similarity search alone earns no learning credit.

Sources:
- https://www.cs.auckland.ac.nz/research/groups/ai-cbr/classroom/cbr-review.html
- https://doi.org/10.1017/S0269888906000646

## 2. Architecture decisions recommended from this research

### Decision A — Stable kernel, developmental competence
Keep a small, trusted runtime with primitive operations: parsing tokens, creating typed structures, unification, graph/relational operations, inference, task decomposition, validation, and controlled procedure execution.

Allow the learned layer to expand:
- vocabulary and lexical senses;
- grammatical constructions;
- concepts and relations;
- domain theories and beliefs;
- reusable reasoning strategies;
- restricted procedures and subroutines;
- meta-level strategies for choosing among methods.

This makes capability independent of a fixed neural parameter count without claiming capability is independent of all resource limits.

### Decision B — A layered learning system, not a single “Teach” importer
Teaching and files are acquisition channels. A teaching event should pass through:
1. segmentation and interpretation;
2. candidate concept/event/proposition construction;
3. type and consistency checks;
4. connection to existing knowledge;
5. question generation for missing/ambiguous details;
6. example and counterexample testing;
7. consolidation with provenance and version history;
8. application to held-out questions.

A direct `Teach:` interface can exist, but it must not write unparsed text into the knowledge base as if it were understanding.

### Decision C — Separate learning targets
Track four distinct learnable object types:
- **Declarative:** what the system believes/knows.
- **Lexical/constructional:** what words and sentence patterns mean in context.
- **Procedural:** how to perform a task or inference.
- **Meta-procedural:** when to choose, combine, stop, or revise procedures.

The fourth category is essential to the user's goal of developing new ways to reason. Initially it should be conservative and limited to changing strategy selection—not rewriting the trusted runtime.

### Decision D — Candidate procedure promotion must be evidence-gated
Procedure lifecycle:
`observed trace -> candidate abstraction -> DSL program -> static checks -> replay -> counterexample search -> held-out transfer -> regression suite -> promotion or rejection`.

Record the candidate's scope and known failure conditions. A procedure that merely memorizes examples must fail the transfer test.

### Decision E — Language learning is staged and interactive
Start with a small explicit teaching/interaction grammar so the system can be taught safely. Learn additional lexical senses and constructions through:
- paired examples that differ in one meaning-bearing feature;
- paraphrase and contrast examples;
- correction and clarification;
- composition of already learned constructions;
- tests on new sentences and contexts.

The system should say when a sentence falls outside its current coverage. Do not claim unrestricted English understanding at the first milestone.

### Decision F — Resource control is part of cognition
Every reasoning task receives a budget: steps, depth, candidate count, memory, and deadline. The scheduler should estimate whether a next operation is worth its cost. It may answer with current evidence, ask for missing information, perform a bounded search, or defer.

## 3. A concrete learning example

Suppose the system is taught:
- A robin is a bird.
- A bird is an animal.
- Birds have wings.

The first success is not merely repeating those sentences. The system should:
1. construct typed concepts and relations;
2. infer that a robin is an animal, with a trace;
3. infer that a robin has wings only if the quantified scope of “birds have wings” supports that conclusion;
4. represent the statement's scope and any exceptions;
5. answer a new question using the relation chain;
6. explain which premises support the answer.

Then give it counterexamples or exceptions. It must revise the scope instead of blindly overwriting all related facts.

For procedural learning, give it several examples of a small transformation task. It may propose a reusable procedure, but it must pass unseen examples and counterexamples before it is retained.

## 4. Critical design warning: “empty” cannot mean “no prior capability”
An absolutely empty program cannot interpret the word `Teach`, distinguish a question from a statement, or know how to store a concept. Gaifia therefore needs a minimal innate substrate:
- a tokenizer and a tiny interaction grammar;
- typed symbolic constructors;
- a small set of general inference/control operations;
- a teaching/feedback protocol;
- validators and resource guards.

This is not a pretrained model or a large hand-authored knowledge base. It is the initial learning machinery. The target is to minimize built-in domain knowledge while giving the system enough machinery to acquire more.

## 5. Revised research risk ranking

| Risk | Severity | Reason | Mitigation |
|---|---|---|---|
| Broad English understanding without neural models | Critical | Parsing ambiguity, idioms, context, world knowledge, and coverage are difficult. | Staged compositional language scope; explicit ambiguity; teach-by-example; measure coverage honestly. |
| Generalizing new procedures | High | Small example sets permit overfitting. | Restricted DSL, counterexamples, held-out tests, replay, regression. |
| Search/resource explosion | High | ILP, synthesis, and inference can branch combinatorially. | Typed DSL, pruning, step/depth budgets, scheduler, timeouts. |
| Contradiction and belief revision | High | New evidence can invalidate derived knowledge. | Provenance/dependency graph, truth maintenance, versioning, retraction. |
| Confusing memory with intelligence | High | Large memory can improve retrieval without improving reasoning. | Transfer tests and ablation against retrieval-only baseline. |
| Self-modification safety | High | New procedures can be unsafe or corrupt core behavior. | Protected kernel, sandbox, signed/versioned procedure store, rollback. |
| Mobile resource fit | Medium | Graphs and search may grow. | Compact storage, lazy access, bounded working set, device profiling. |

## 6. What we should prototype first

Do not start with a full English chatbot. Build independent research prototypes in this order:

1. **P0 — Formal meaning/inference kernel:** typed facts, variables, unification, proof provenance, contradiction handling, bounded deduction.
2. **P1 — Learning from examples:** a small ILP-style learner for a restricted relation/rule language; test generalization.
3. **P2 — Experience-to-procedure:** capture solution traces, propose a DSL procedure, use counterexamples and held-out tests, compare speed/correctness.
4. **P3 — Incremental language slice:** learn a small set of English constructions and map them to formal meanings; test minimal pairs and paraphrases.
5. **P4 — Integrated teach-and-apply loop:** user teaching, ambiguity questions, knowledge integration, application, feedback, and consolidation.
6. **P5 — Meta-strategy development:** learn when a procedure is useful, when to decompose, when to ask, and when to stop.

The first prototypes should be small deterministic CPU programs. GitHub-hosted runners can execute unit tests and reproducible benchmarks. They are not a substitute for measuring the eventual Android device.

## 7. What this research does not establish

- It does not prove that non-neural methods can match GPT-level language understanding.
- It does not prove that symbolic learning can scale to arbitrary open-domain knowledge.
- It does not establish that Gaifia will become generally intelligent.
- It does not show any measured speed, memory, or capability result yet.
- It does not justify calling a stored rule or imported dataset “training” unless the system demonstrates improved performance on new tasks.

## 8. Phase 1 conclusion

The best-supported direction is a **resource-bounded developmental symbolic cognitive system** with a protected primitive kernel and a growing, testable layer of concepts, language constructions, procedures, and meta-procedures.

The differentiator should not be a larger knowledge graph or a larger rule list. It should be a measurable cycle in which experience produces candidate new methods, those methods are challenged by counterexamples, and only demonstrated generalizable improvements become part of the system's competence.

This is a defensible research programme. It is not yet proof of general intelligence.
