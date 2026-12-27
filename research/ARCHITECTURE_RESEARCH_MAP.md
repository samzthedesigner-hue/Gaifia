# Gaifia Architecture Research Map

**Purpose:** Keep architecture decisions tied to reproducible evidence. This map separates demonstrated mechanisms from hypotheses and open research; it is not a claim that Gaifia is already generally intelligent.

**Current verified baseline before G21:** G0–G20 regression passed 113 tests, 0 failures, and G19/G20 benchmarks completed in run 52146859286. G21 source-reliability implementation and tests are committed; its CI benchmark is pending.

## 1. Evidence ledger

| Capability | Current evidence | What is actually demonstrated | Boundary |
|---|---|---|---|
| Typed symbolic state and provenance | G0 | Typed terms, records, dependencies, status/version updates, deterministic snapshots and explicit budgets | In-memory substrate; no durable transactional cognition |
| Positive inference | G1–G2 | Typed Horn-rule inference and semi-naive incremental closure; differential tests against a reference evaluator | Positive, function-free rules; no deletion/retraction |
| Learning relational procedures | G3–G5 | Bounded rule induction from labelled examples; multi-episode counterexample revision; transfer to disjoint generated entities | Narrow two-link grammar and synthetic data |
| Variable-size relational structure | G6–G8 | Bounded linear chains and connected branching graph patterns; selection between two predefined families | Fixed grammars, binary predicates, bounded search |
| Abstraction and reuse | G9–G10 | Factoring common prefixes into intermediate relations; projected semantic equivalence and reduced join counts on tested workloads | Prefix factoring only; operation counts are not hardware speed |
| Observation-first discovery | G11 | Frequent typed two-edge motifs can be proposed directly from observations without target rules | Frequency is not meaning or utility |
| Contrastive evaluation and revision | G12 | Positive/negative labels can reject frequent distractors and counterexamples can make proposals ineligible | Labels are supplied externally; same-observation evaluation; not autonomous inquiry |
| Active evidence selection | G13 | Hypothesis-disagreement selects labels that distinguish a supplied finite hypothesis set; 2 queries versus 5 average random queries in one controlled toy problem | One synthetic problem; supplied hypotheses; noiseless oracle; not connected to an external evidence source |
| Non-relational procedural learning | G14 | Bounded arithmetic expressions learned from examples; ambiguity and counterexample handling; held-out transfer on four arithmetic function families | Tiny supplied grammar, noiseless synthetic data, no autonomous example selection or persistent promotion |
| Persistent cognitive state | G15 | File-backed snapshots survive restart; integrity digest, dependency-aware reload, staged atomic replacement and explicit snapshot rollback | Single-process local file prototype; no multi-process locking, authenticated integrity, automatic dependency invalidation or memory consolidation |\n| Persistent procedural competence | G16 | Arithmetic procedure candidates are trained, independently validated, stored with provenance, reloaded and applied to unseen inputs | Only G14 arithmetic grammar integrated; finite validation; relational procedures not yet in shared lifecycle |
| Shared procedure lifecycle | G17 | Arithmetic and relational procedures use one validated persistent promotion/execution API | Two adapters only; no broad cross-domain learning claim |
| Robust active inquiry | G18 | Missing answers remain missing; independent audit failure blocks candidate selection | Synthetic finite candidate sets; no open-world discovery |
| Multi-world question selection | G19 | Disagreement averaged 2.40 queries versus 3.53 random across 30 clean paired worlds; both passed finite audits | One synthetic generator; target included; clean labels |
| Adverse-evidence inquiry | G20 | Across six conditions and 20 paired worlds each, disagreement used fewer queries; random had more audit-passing selections under noisy conditions; both abstained in all deliberately misspecified worlds | Synthetic finite worlds; no source reliability learning or real domain adaptation |
| Anchor-calibrated source reliability | G21 | Beta-smoothed source accuracy from disjoint labelled anchors; weighted/majority aggregation; abstention and Brier/ECE diagnostics | CI pending; assumes stable source reliability and trusted anchors; weighted scores are not guaranteed calibrated probabilities |

## 2. Proposed architecture (not yet validated as an integrated system)

A resource-bounded cognitive system with:
- **Protected kernel:** typed primitives, restricted execution, validators, resource guards, deterministic audit, versioned commits and rollback.
- **Shared cognitive state:** observations, episodes, entities/terms, beliefs, concepts, procedures, goals, inquiries, justifications, provenance and budgets.
- **Cognitive controller:** task interpretation, decomposition, scheduling, delegation, monitoring, stopping and user-approval boundaries.
- **Representation and reasoning services:** multiple linked representations over shared state, with bounded inference and explicit uncertainty.
- **Learning and discovery:** declarative, lexical/constructional, procedural and meta-procedural change; candidate changes remain proposals until independently validated.
- **Inquiry and evaluation:** select informative observations or questions, compare hypotheses, acquire evidence and revise.
- **Memory and consolidation:** working, episodic, semantic, procedural and lexical/constructional memory with provenance-aware revision and selective forgetting.
- **Language interface:** map natural-language input into grounded internal structures and express results with uncertainty; language is an interface and competency, not the whole intelligence.

This is a hypothesis for an eventual unified architecture, not a decision to freeze these modules or their implementation boundaries.

## 3. Critical open questions and research order

### A. Evidence acquisition / active inquiry
Can Gaifia choose which missing labels or observations best distinguish competing hypotheses under a fixed cost budget? Compare random sampling, uncertainty sampling and hypothesis-disagreement/information-gain selection. Evaluate on hidden labels, distractors, noisy labels and distribution shifts. Prevent leakage: the query selector must not see withheld answers.

### B. Learning beyond relational motifs
Can the same learning lifecycle acquire mathematical procedures, algorithmic procedures and causal/event structure without hand-authoring each task grammar? Require transfer to new surface forms and task instances, counterexamples, and ablations against memorization.

### C. Language grounding
Can natural-language examples be mapped into typed entities, relations, events, constraints and procedures, with ambiguity and provenance retained? Begin with controlled compositional language, then paraphrases and unseen combinations. Do not claim language understanding from keyword mapping alone.

### D. Integrated memory and durable revision
Can multiple learning episodes be committed, consolidated, contradicted, retracted and recovered safely? Test persistence across process restarts, provenance chains, dependency invalidation, rollback, selective forgetting and regression.

### E. Unified control / autonomy
Can one controller choose among reasoning, inquiry, learning, memory and specialist procedures while respecting resource budgets and authorization? Test task decomposition, tool selection, interruption, recovery, stopping and safe approval gates.

### F. Efficiency and deployment
Measure actual peak memory, wall time, CPU, energy where possible, and scaling on ordinary CPU and constrained mobile hardware. Current CI runtimes and join counts are not sufficient evidence of mobile feasibility.

## 4. Competing hypotheses to test

1. **Symbolic-first developmental core:** explicit typed representations and program-like procedures can support meaningful learning and transfer at low resource cost.
2. **Hybrid representations:** several linked representations may be necessary; no single graph/rule form will handle language, mathematics, events and procedures well.
3. **Incremental local adaptation:** targeted local updates and reusable procedures may be more efficient than repeatedly recomputing global state.
4. **Inquiry as a core capability:** learning quality may depend as much on selecting informative evidence as on the induction algorithm.
5. **Memory as cognitive state:** durable, revisable state with provenance may be essential; a retrieval-only external store is insufficient.

These are hypotheses, not established findings. Compare alternatives empirically rather than selecting the most appealing one.

## 5. Training and test policy

Gaifia currently has **algorithmic learning-mechanism tests**, not neural-weight training. G3–G16 test induction, abstraction, generalization, contrastive evaluation, active inquiry, bounded arithmetic procedure learning and persistence. They do not train a neural model or prove general intelligence.

For every new learning mechanism:
1. Define train/validation/test separation and prevent leakage.
2. Compare against memorization, simple heuristics and a transparent upper bound.
3. Test disjoint entities, new task instances, paraphrases or domain shifts as appropriate.
4. Inject counterexamples, noise, missing evidence and contradictory evidence.
5. Test resource exhaustion and verify no partial candidate is silently promoted.
6. Record exact metrics, costs, seeds, versions and CI logs.
7. Keep candidate proposals separate from trusted competence; require independent validation and rollback.
8. Add ablations to identify which mechanism caused any improvement.

## 6. Phase A exit criteria — not yet met

Do not declare architecture readiness until Gaifia demonstrates, in one integrated reproducible system:
- at least three materially different domains (for example relational reasoning, mathematical/procedural tasks and compositional language);
- learning from examples or interaction rather than importing finished rules;
- held-out transfer and meaningful counterexample-driven revision in each domain;
- shared concepts or procedures reused across domains;
- persistent memory with provenance, contradiction handling and safe rollback;
- active evidence selection that outperforms random selection under equal budgets;
- resource measurements on ordinary CPU, plus a constrained-device feasibility profile;
- independent baselines, ablations and repeated seeded runs;
- a unified controller that coordinates these capabilities without bypassing validation or safety constraints.

Passing these criteria would justify selecting and freezing an initial architecture for broader training—not claiming human-level or general intelligence.

## 7. Immediate next research sequence

**G13 is implemented and has passed its initial controlled test.** The disagreement selector identified the hidden target hypothesis in two queries, compared with an average of five queries for 30 seeded random runs on the same deliberately constructed finite problem. This is only an initial proof of mechanism; the candidate set is supplied and the oracle is noiseless.

Next:
1. **Broaden active-inquiry evaluation:** use multiple generated worlds, noisy labels, missing observations, candidate misspecification and distribution shifts; retain an untouched final test set.
2. **G14 arithmetic benchmark:** initial cross-family transfer tests now pass for addition, subtraction, multiplication and square-plus. Broaden this with repeated generated targets, noise, input-distribution shifts and stronger baselines.
3. **G15 persistence prototype:** verified atomic file-backed snapshots, integrity validation, restart recovery and explicit rollback. Next add dependency-aware invalidation, episodic/semantic/procedural organization and consolidation.
4. **Language bridge:** teach a small compositional vocabulary and constructions and test unseen combinations.
5. **Integrated learning loop:** connect inquiry, reasoning, learning, memory and verification through one controller only after their interfaces are stable.


## 8. Active-inquiry literature notes

The G13 comparison should not assume that disagreement automatically equals information gain.

- **Uncertainty sampling** selects cases the current learner finds least certain. It is a useful low-cost baseline, but uncertainty estimates can be poorly calibrated and may over-focus on outliers. See Nguyen, Shaker & Hüllermeier, [How to measure uncertainty in uncertainty sampling for active learning](https://doi.org/10.1007/s10994-021-06003-9).
- **Query-by-committee / hypothesis disagreement** selects examples on which currently plausible hypotheses disagree. This fits Gaifia's explicit candidate/version-space setting more naturally than pretending it has calibrated neural probabilities. See the [active-learning survey by Tharwat & Schenck](https://doi.org/10.3390/math11040820).
- **Representativeness and diversity** matter: a query can be uncertain yet atypical or redundant. Candidate query scoring should eventually consider whether a point is representative and whether it adds evidence not already covered. See the [survey of active-learning query strategies](https://doi.org/10.1007/s11390-020-9487-4).
- **Evaluation itself is easy to bias.** Active-learning comparisons need fixed query budgets, repeated seeds, leakage-free hidden labels, appropriate passive/random baselines and a final untouched test set. See Lüth et al., [Navigating the Pitfalls of Active Learning Evaluation](https://papers.neurips.cc/paper_files/paper/2023/hash/1ed4723f12853cbd02aecb8160f5e0c9-Abstract-Conference.html).

**Gaifia-specific implication:** implement deterministic hypothesis-disagreement first, not a probability-based uncertainty score unless calibrated probabilities are actually available. Compare it with random selection under identical label and compute budgets. Then add a separate uncertainty baseline only if Gaifia can define and validate an explicit uncertainty measure. Keep the final test labels inaccessible to the query selector.


## Current gate status — 2026-12-27

- G17 shared procedure lifecycle: **implemented and CI-verified**. Arithmetic and relational adapters use the same persistent promotion/execution contract while retaining separate semantics. Run 52144093794: 97 tests passed.
- Next: G18 robust active inquiry under noisy, missing and shifted evidence, with random and uncertainty baselines. Do not interpret G17 as cross-domain concept transfer.


### G18 — next experiment

See [G18 robust active inquiry protocol](G18_ROBUST_ACTIVE_INQUIRY.md). Evaluate disagreement-guided inquiry across multiple generated worlds, noisy/missing answers, distribution shift and misspecified hypothesis sets; compare random, uncertainty and information-gain baselines. G18 is drafted only, not implemented or tested.
