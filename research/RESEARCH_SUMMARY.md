# Research Summary: Lightweight Developmental Cognitive AI

**Date:** 2026-12-26  
**Purpose:** Establish a practical research foundation for an independently developed, non-neural, text-first AI that can learn incrementally on consumer hardware.  
**Evidence labels:** `Established` = described in cited research/project documentation; `Proposal` = Gaifia design hypothesis; `Unproven` = requires implementation and experiments.

## 1. Research question

Can we build a text-based system whose capabilities are not tied to a fixed neural parameter count, by combining explicit meaning representations, bounded reasoning, experience-based procedural learning, memory, and mechanisms for constructing and validating new procedures?

The project must distinguish:
1. **Knowledge:** facts, concepts, relations, events, and explanations acquired.
2. **Procedures:** reusable methods for interpreting, reasoning, and solving tasks.
3. **Architecture:** the primitive operations and control mechanisms available to the system.
4. **Performance:** what the system can reliably do, under stated time and memory budgets.

Increasing stored knowledge is not automatically increasing intelligence. Likewise, a small architecture is not automatically capable of general intelligence.

## 2. Constraints and intended operating envelope

- Text-only first; English first.
- No pretrained model weights, Transformer, neural-network inference, external LLM API, or downloaded model as a required component.
- No GPU requirement for core operation or training.
- Must be testable on ordinary CPU hardware; initial development target is an 8 GB RAM laptop and later a constrained Android device.
- Learning must update selected knowledge/procedures incrementally rather than require retraining a monolithic model.
- The system must show its evidence, uncertainty, and reasoning trace sufficiently for debugging.
- Teaching commands and datasets are allowed as input channels, but not as the intelligence itself.
- Retrieval methods may support memory access but cannot be the sole method of understanding or answering.

**Resource caveat:** non-neural does not mean cost-free. Large symbolic searches, unbounded rule firing, huge graphs, and unrestricted program synthesis can consume substantial CPU and memory. Resource budgets and stopping rules are mandatory.

## 3. Existing research foundations worth adapting

### 3.1 Soar — integrated cognitive architecture and chunking
**Established:** Soar models problem solving through states, operators, working memory, and long-term procedural knowledge. Its experience-based chunking mechanism summarizes subgoal problem solving into new productions. A learned chunk can make a future similar problem cheaper and can transfer to related, not-yet-seen situations. Soar documentation also discusses semantic and episodic memory and several learning mechanisms.

**Gaifia use:** study chunking as a model for turning a verified reasoning episode into a reusable procedure. Do not copy Soar wholesale. Investigate safeguards against over-generalized or incorrect learned procedures.

Sources:
- https://soar.eecs.umich.edu/soar_manual/02_TheSoarArchitecture/
- https://soar.eecs.umich.edu/soar_manual/04_ProceduralKnowledgeLearning/
- https://soar.eecs.umich.edu/home/About/

### 3.2 ACT-R — interaction of declarative and procedural knowledge
**Established:** ACT-R is a cognitive architecture/theory in which declarative knowledge (what is known) and procedural knowledge (how to act) interact through a production system and specialized modules. Its research is useful for studying retrieval, activation, utility, goals, and how knowledge influences action selection.

**Gaifia use:** borrow the distinction between knowing a proposition and possessing a procedure that uses it. Study bounded working buffers and controlled access to long-term memory. Avoid copying subsymbolic activation parameters as a hidden substitute for a large learned model.

Sources:
- https://act-r.psy.cmu.edu/
- https://doi.org/10.1037/0033-295X.111.4.1036

### 3.3 NARS — reasoning with insufficient knowledge and resources
**Established:** NARS explicitly studies intelligence as adaptation while working with insufficient knowledge and limited resources. Its approach includes uncertain beliefs and inference such as deduction, induction, abduction, and revision, with dynamically organized memory. A 2026 introduction describes the project's theory, formal model, and implementations.

**Gaifia use:** study truth/uncertainty representation, evidence revision, resource-bounded inference selection, and the principle that the system must make useful decisions despite incomplete information. Evaluate how much of this can be implemented simply and efficiently.

Sources:
- https://cis.temple.edu/~pwang/NARS-Intro.html
- https://cis.temple.edu/~pwang/Publication/NARS-22.pdf

### 3.4 Case-based reasoning
**Established:** case-based reasoning uses prior problem/solution episodes to help solve a new problem, usually with retrieval, reuse, revision, and retention.

**Gaifia use:** use experience as more than transcript storage. A stored case should include the problem representation, attempted method, outcome, conditions, confidence, and later corrections. Reuse must be checked for relevant structural similarity and changed circumstances.

Background:
- https://www.igi-global.com/dictionary/case-based-reasoning/3507 (terminology reference; seek stronger primary sources during detailed design)

### 3.5 Program synthesis and inductive procedure discovery
**Established:** program synthesis studies constructing programs that satisfy specifications or examples. Approaches include enumerative search, constraint solving, stochastic search, and deduction-based synthesis. It is powerful but can face enormous search spaces and ambiguity.

**Gaifia use:** investigate a tightly restricted domain-specific procedure language. The AI may propose new small procedures from examples and constraints, then test them against held-out cases and invariants. It must not execute arbitrary generated code. Candidate procedures need sandboxing, resource limits, provenance, rollback, and regression tests.

Sources:
- https://doi.org/10.1561/2500000010
- https://cmu-program-analysis.github.io/2024/resources/program-analysis.pdf

### 3.6 Continual learning, stability and plasticity
**Established:** continual learning studies incremental acquisition and use of knowledge over time. A central challenge is catastrophic forgetting; a useful framing is balancing stability (preserve what remains useful) and plasticity (adapt to new information). The literature includes neural methods, so Gaifia must selectively extract general learning/evaluation concepts rather than adopt neural algorithms.

**Gaifia use:** maintain versioned beliefs and procedures, record dependencies and evidence, detect contradictions, support revision and retraction, and regression-test prior skills after each learning update.

Sources:
- https://pubmed.ncbi.nlm.nih.gov/38407999/
- https://pubmed.ncbi.nlm.nih.gov/41183437/

### 3.7 Developmental cognition and language grounding
**Established research area:** developmental cognitive science studies how cognitive abilities emerge through interaction, learning, social input, and increasingly complex representations. Computational language understanding also includes symbolic parsing, semantic parsing, compositional semantics, and grounded language learning.

**Gaifia use:** define a staged curriculum from lexical/grammatical competence to compositional meaning, reference, temporal relations, negation, conditionals, causal explanations, and dialogue state. Do not assume that a parser plus a dictionary equals language understanding. The architecture must preserve ambiguity and ask for clarification when multiple interpretations remain plausible.

**Research gap:** a robust, broad-coverage English understanding system without neural language models is a major challenge. This is likely the hardest initial subsystem and must be measured separately from reasoning over already-structured input.

## 4. Candidate synthesis for Gaifia

The recommended research direction is a **developmental, resource-bounded cognitive architecture** with these interacting capabilities:

1. **Language interpretation:** incremental lexical, syntactic, semantic, pragmatic, and discourse interpretation; ambiguity is represented, not silently guessed.
2. **Meaning model:** typed concepts, entities, events, attributes, relations, time, modality, negation, quantification, and provenance.
3. **Working state and goals:** a bounded representation of the current dialogue, active question, subgoals, assumptions, and partial results.
4. **Knowledge memory:** versioned declarative knowledge with evidence, source, confidence, scope, and contradiction links.
5. **Experience memory:** episodes containing context, question/problem, chosen operations, intermediate steps, outcome, and feedback.
6. **Procedural memory:** executable but restricted cognitive procedures with preconditions, effects, evidence, tests, versioning, and rollback.
7. **Reasoning scheduler:** chooses among deduction, induction, abduction, analogy/case reuse, decomposition, and question-asking under CPU/time budgets.
8. **Learning and consolidation:** converts validated episodes into concepts, relations, and candidate procedures; tests for transfer and regression before promotion.
9. **Metacognitive monitor:** estimates uncertainty, detects missing premises and contradictions, selects when to stop, and reports why it cannot conclude.
10. **Language generation:** expresses supported conclusions in clear English and distinguishes known facts, inference, assumptions, and unknowns.

These are functional roles, not necessarily ten separate processes or services. The implementation should be small, integrated, and data-oriented.

## 5. How this differs from the previous retrieval chatbot

A previous design based on category-labelled teaching, TF-IDF, fuzzy matching, and RAG can locate relevant text. Those mechanisms can be useful for search and evidence lookup, but by themselves they do not establish:
- compositional understanding of a sentence;
- explicit representation of who did what to whom, when, and under what conditions;
- inference across multiple premises;
- learning a reusable method from a successful problem-solving episode;
- validating whether a new procedure generalizes;
- revising beliefs when evidence changes;
- tracking the provenance and scope of a conclusion.

Gaifia must be tested on these capabilities directly. It may use search as one tool, never as a proxy for cognition.

## 6. The learning lifecycle to prototype

Proposed lifecycle:

1. **Acquire:** receive dialogue, direct teaching, or a document.
2. **Interpret:** convert input into candidate meanings; preserve ambiguity.
3. **Normalize:** identify concepts, entities, events, relations, time, modality, and source.
4. **Connect:** link the candidate information to existing concepts and episodes.
5. **Check:** identify contradictions, missing context, unsupported generalizations, and source reliability.
6. **Reason:** derive consequences or identify what must be asked/tested.
7. **Validate:** use explicit examples, counterexamples, consistency checks, and held-out transfer cases.
8. **Consolidate:** promote only supported knowledge/procedures; retain provenance and version history.
9. **Apply:** use the acquired knowledge/procedure on new inputs.
10. **Review:** detect failure, revise or retract the relevant item, and rerun regression tests.

A `Teach:` interface may remain as a convenient user-facing acquisition command, but it must feed this lifecycle rather than write raw text directly into a retrieval index.

## 7. Critical unresolved questions

- What compact representation supports both natural-language composition and reliable reasoning?
- How can broad English input be parsed without a pretrained language model?
- What is the smallest useful restricted procedure language for learned reasoning?
- How can the system decide whether a candidate procedure is genuinely general rather than memorizing examples?
- How should confidence and evidence be calibrated for deduction, induction, and abduction?
- How can contradictory or context-specific knowledge coexist without destructive overwrites?
- How can reasoning be scheduled under strict CPU, memory, and latency budgets?
- What forms of self-modification are safe, inspectable, and reversible?
- How can we measure capability growth independently of database size and number of stored rules?

## 8. Scientific and engineering honesty

The proposed architecture is not proven to reach GPT-level language fluency or general reasoning. Current cognitive architectures and symbolic systems demonstrate useful mechanisms, not a solved path to frontier-model capability. A small symbolic system may perform strongly on bounded tasks and fail on open-ended language. The project must publish both successes and failures.

No model will be described as "trained" merely because facts were imported. No test will be called a pass without a defined expected result and reproducible execution. No capability claim will be based solely on curated examples.

## 9. Initial research conclusion

The strongest path is not to choose one existing theory. It is to combine:
- Soar-inspired experience-to-procedure learning;
- ACT-R-inspired declarative/procedural distinction and bounded cognitive control;
- NARS-inspired uncertain, resource-bounded reasoning;
- case-based reuse of structured experiences;
- restricted program synthesis for proposing new procedures;
- continual-learning principles for stability, revision, and regression;
- compositional language and semantic representation research.

The novel work is in the integration, the learning/validation loop, and the ability to develop new procedures safely—not in claiming that these established ideas are new.

**Next action:** turn this synthesis into explicit data structures, operation contracts, scheduler rules, and falsifiable prototype tests in the architecture proposal.


## Integrated architecture milestone — 2026-12-26

The current component research has been consolidated into `research/INTEGRATED_COGNITIVE_ARCHITECTURE.md`. It specifies one shared cognitive state and scheduler; typed module contracts for language, goals, workspace, reasoning, inquiry, learning/discovery, validation, memory, and consolidation; end-to-end task/learning/failure/self-improvement cycles; restricted execution and permission boundaries; resource budgets; versioned change/rollback; and sequential G0–G6 implementation gates.

This is a research/design milestone only. Gaifia has no implementation, no passing AI capability tests, and no measured performance results as of this date.


## 10. Next research-to-implementation phase — 2026-12-27

The most important remaining gap is executable evidence. The next prototype is a structured typed reasoning and learning kernel, not a broad chat interface.

Research reviewed for this phase:
- Soar experience-based chunking and its generality/correctness concerns: https://soar.eecs.umich.edu/soar_manual/04_ProceduralKnowledgeLearning/
- Popper-style generate-test-constrain inductive logic programming: https://link.springer.com/article/10.1007/s10994-020-05934-z
- Incremental materialized-view maintenance, including counting and DRed: https://www.cs.umd.edu/projects/hermes/publications/abstracts/mvi.html
- Hugging Face Dataset Viewer API and streaming: https://huggingface.co/docs/dataset-viewer/quick_start and https://huggingface.co/docs/datasets/main/stream

The first experiment compares full recomputation with incremental insertion/retraction, using full recomputation as the correctness oracle. The next learning experiment induces restricted relational rules from positive, negative and near-miss examples, then tests held-out transfer and counterexample revision. Synthetic generators provide known ground truth before external corpora are introduced.

The implementation gates are G0 trusted substrate, G1 sound reasoning, G2 incremental equivalence, G3 demonstrated learning, and G4 resumable training. Tool-use learning begins with typed mock tools; identity and personality are versioned behavioural targets; safety recognition is learned while enforcement remains protected in the kernel.

See [First Executable Learning Engine](FIRST_EXECUTABLE_LEARNING_ENGINE.md) for the complete experiment protocol. No code, dataset ingestion, or learning result has yet been produced.
