# Autonomous Question Discovery and Evidence-Seeking

**Date:** 2026-12-26  
**Status:** Research-derived architecture proposal; not implemented or empirically tested.

## 1. Research question

Can Gaifia decide what it should learn next, instead of waiting for a user to provide every fact, task, or correction?

The proposed answer is a bounded **question-and-investigation controller**. It observes the state of its own knowledge, representations, procedures, predictions, and goals; identifies actionable gaps; proposes questions or safe experiments; estimates their value and cost; and selects a next step. It does not imply unrestricted autonomy, human-like feelings, or guaranteed discovery.

## 2. Research findings

### Curiosity is not simply novelty seeking

Poli et al. (2024), *Curiosity and the dynamics of optimal exploration*, reviews the shift from uncertainty reduction alone toward learning progress: exploration is useful when it improves the learner's ability, not merely when it encounters something surprising. Their synthesis also emphasizes balancing information seeking against other drives and constraints. This supports tracking both uncertainty and measurable competence change.  
Source: https://www.sciencedirect.com/science/article/pii/S1364661324000287

Ten, Oudeyer and Moulin-Frier (2022), *Curiosity-Driven Exploration*, surveys diverse computational approaches to intrinsically motivated information seeking. The important implication is that curiosity is not one universal score or mechanism; approaches differ in what they seek, how they choose actions, and how they measure progress.  
Source: https://www.cambridge.org/core/books/abs/drive-for-knowledge/curiositydriven-exploration/D545C1583CE3E0765BB9E5F6C5766268

### Questions can discriminate between competing hypotheses

Active-learning and concept-learning research shows why a learner should select queries that distinguish plausible hypotheses, rather than ask for random additional examples. Expected information gain is one useful criterion when the hypothesis set and likelihood model are sufficiently well-defined. Human concept-learning experiments have studied active question selection in precisely this way.  
Sources:
- Movellan & Nelson, *Active inference in concept learning*: https://papers.neurips.cc/paper/1931-active-inference-in-concept-learning.pdf
- *A Unifying Computational Framework for Teaching and Active Learning*: https://onlinelibrary.wiley.com/doi/full/10.1111/tops.12405
- Tsividis et al., *Information Selection in Noisy Environments with Large Action Spaces*: https://gershmanlab.com/pubs/Tsividis14.pdf

However, information gain is not the same as usefulness. A query can sharply reduce uncertainty about an irrelevant distinction, rely on unreliable answers, or cost more than the decision it could improve. Gaifia must include relevance, answer reliability, actionability, and cost.

### Learning progress provides a second signal

A question or task may be valuable because it improves performance on a task family. Gaifia should measure progress against a frozen baseline and held-out examples, not treat novelty or surprise as reward by itself. Learning progress can be misleading when the task distribution changes, the learner overfits, or the measurement set is too small; therefore it is a prioritization signal, not proof of intelligence.

### Scientific discovery is an iterative loop, not a single generator

Recent automated-discovery systems emphasize repeated cycles of hypothesis generation, experiment design, result interpretation, and hypothesis revision. AutoDiscovery (2025) explores hypothesis selection using Bayesian surprise and progressive widening; Robin (2025) describes a research workflow that iterates across literature, hypotheses, experiments, and analysis. These systems use large language models and/or external research infrastructure, so they are **not implementation templates** for Gaifia's non-neural CPU-first core. Their relevant contribution is the structure of the discovery loop and the need to evaluate hypotheses against observations.  
Sources:
- AutoDiscovery (2025): https://arxiv.org/abs/2507.00310
- Robin (2025): https://arxiv.org/abs/2505.13400
- Ding & Li (2025), evidence and limitations in generative-AI scientific discovery: https://www.nature.com/articles/s41598-025-93794-9

### Novelty and surprise are insufficient objectives

A system that maximizes surprise can chase noise, unreliable sources, or bizarre low-value hypotheses. Research on information selection also highlights the trade-off between query scope and reliability. Gaifia should prefer questions that are discriminating, answerable, relevant to a goal or capability gap, and safe within its permissions and resource budget.

## 3. Four distinct reasons to investigate

Gaifia must preserve the distinction between:

1. **Epistemic inquiry — What is true?** Resolve a contradiction, test a factual hypothesis, or learn a missing relation.
2. **Instrumental inquiry — What helps achieve the current goal?** Determine which unknown affects a planned decision or task.
3. **Competence inquiry — What procedure works?** Identify why a task repeatedly fails or which method transfers to new cases.
4. **Representational inquiry — What distinction or structure is missing?** Determine whether current concepts, roles, dimensions, or event structures collapse important cases.

These motivations may share the same candidate and evaluation infrastructure, but they must retain their type and objective. An epistemic question should not be silently treated as permission to act, and a practical goal should not justify inventing facts.

## 4. Sources of candidate questions

Candidate questions are generated from explicit, inspectable signals:

- unresolved contradiction or competing belief;
- a prediction that failed or was repeatedly inaccurate;
- an unsupported inference or missing premise;
- a task that repeatedly reaches the same dead end;
- a procedure that works on examples but fails on held-out variants;
- a concept with repeated exceptions or collapsed distinctions;
- an unknown dependency that changes a current decision;
- an unexplained difference between contexts;
- an untested newly learned operator or representation;
- a capability plateau where additional examples no longer improve held-out performance;
- a user's explicit learning goal or request.

Each candidate records its origin, motivation type, affected goal/capability, assumptions, expected answer forms, evidence needed, and the memory/representation/procedure versions it depends on. The system must not manufacture a knowledge gap merely to keep itself busy.

## 5. Candidate question construction

A candidate should be framed so that plausible answers lead to distinguishable updates or decisions.

Recommended process:

1. Identify the unresolved target: proposition, relation, concept boundary, procedure choice, representation, or decision.
2. Enumerate a small bounded set of competing hypotheses or possible outcomes.
3. Identify what observation, example, correction, or experiment would discriminate between them.
4. Check whether the answer is obtainable through an allowed channel.
5. Prefer the smallest question that resolves the relevant distinction.
6. State what would change under each plausible answer.
7. Preserve alternative explanations when one answer cannot be uniquely identified.

Question forms include:
- clarification request to the user;
- request for a positive, negative, or near-miss example;
- request for missing context or a source;
- internally generated synthetic test case;
- sandboxed execution of a candidate procedure;
- comparison of competing representations against a held-out fixture.

A question is not useful merely because it is grammatically well-formed. It must have an explicit target and a possible update.

## 6. Choosing what to investigate

Do not force all factors into an unjustified universal scalar. Use a staged decision procedure:

### Stage A — Hard eligibility filters
Reject or defer candidates that:
- require unauthorized network, file, device, account, or real-world access;
- create external side effects;
- exceed step, time, memory, candidate, or experiment budgets;
- have no identifiable evidence path;
- depend on unsupported language or unavailable observations;
- duplicate a resolved question without a new reason.

### Stage B — Estimate decision-relevant value
For eligible candidates, record:
- relevance to an active goal or important capability gap;
- expected discrimination among live hypotheses;
- expected learning progress on a defined held-out task family;
- probability that the answer changes a decision or model;
- reliability and coverage of the answer source;
- downstream dependencies unlocked;
- risk of misleading or destabilizing updates.

### Stage C — Estimate cost
Estimate interaction cost, CPU time, memory, number of tests, waiting time, and opportunity cost. Estimates are approximate and must be compared with observed costs over time.

### Stage D — Rank and select
Use a transparent baseline such as **expected useful change per estimated cost**, subject to hard eligibility and safety filters. Retain the component values and reason for selection. Compare later against fixed priority, round-robin, pure uncertainty-reduction, and learning-progress-only baselines.

If estimates are too weak to rank candidates reliably, choose a cheap discriminating test or ask the user to set the priority. Do not claim optimality.

## 7. Learning progress and stopping

Track competence on versioned task families with:
- frozen training/validation/test splits;
- baseline and post-learning accuracy or task success;
- error categories and calibration/abstention;
- resource cost per solved task;
- transfer to changed surface forms and structurally novel cases;
- regressions on prior task families.

Learning progress is the measured change in held-out competence over a declared interval, adjusted for task difficulty and available evidence. A noisy short-term improvement is not enough to promote a curiosity policy.

Stop or pause investigation when:
- the relevant question is resolved to the required standard;
- no available test can discriminate current hypotheses;
- expected useful change is lower than cost;
- the budget is exhausted;
- the answer requires authorization;
- uncertainty cannot be responsibly reduced with available evidence.

The system may report “unknown,” “not enough evidence,” or “deferred.” It must not treat failure to find a counterexample as proof.

## 8. Investigation modes and autonomy boundary

### P0/P1: internal and user-mediated only
Initial implementation should be limited to:
- inspecting its own provenance-aware memory and test results;
- generating questions about its own unresolved state;
- creating synthetic examples in a deterministic sandbox;
- running bounded tests against candidate procedures and representations;
- asking the user for clarification, correction, examples, or permission.

No autonomous web browsing, repository modification, filesystem exploration, account access, device control, or external experimentation is enabled by this architecture proposal.

### Later, only with explicit authorization
External sources or tools may be added as separately permissioned channels. Every action must specify the resource, purpose, allowed operation, data exposure, and side-effect level. Read-only access is distinct from write access. A user-approved one-time action is not blanket permission for future actions.

Real-world experiments, purchases, messages, deployments, or destructive operations require explicit human approval immediately before execution. Gaifia cannot grant itself permissions or expand its own access.

## 9. Integration with the unified developmental cycle

The question-discovery controller is not a separate agent or brain. It is a control function over shared memory, representations, learning, reasoning, and validation:

`current cognitive state -> gap/strain detection -> candidate questions -> eligibility and value/cost evaluation -> selected inquiry -> evidence/observation -> interpretation -> candidate knowledge/procedure/representation update -> validation -> consolidation -> progress measurement`

The existing shared learning lifecycle remains responsible for interpreting and consolidating results. The inquiry controller only chooses what uncertainty or capability gap to address next. Every resulting change retains episode provenance and version history.

A result may create:
- a declarative belief with evidence and scope;
- a lexical/constructional refinement;
- a revised concept or relation;
- a new or revised procedure;
- a meta-procedure for selecting future inquiries;
- a representation change;
- no change, if evidence is insufficient or the candidate is rejected.

## 10. CPU-first implementation proposal

No neural curiosity model is required. A first version can use:
- typed gap records and provenance queries;
- bounded enumeration of candidate questions from known failure/uncertainty patterns;
- explicit competing hypotheses;
- finite hypothesis discrimination tables;
- symbolic expected-outcome calculations where likelihoods are available;
- deterministic synthetic test generation from typed schemas;
- a transparent heuristic ranker with measured cost estimates;
- a persistent inquiry ledger with status and resumable budgets.

Avoid an unrestricted search over every possible question. Generate candidates only from identified gaps and cap candidate count, hypothesis count, question depth, experiment count, and wall time.

Potential data records:
- `InquiryTrigger`: source event, trigger type, affected object/version, context.
- `InquiryCandidate`: question, motivation type, hypotheses, expected outcomes, evidence channel, cost, permissions, status.
- `InquiryDecision`: eligibility results, component estimates, selected alternative, reason.
- `InquiryObservation`: observed answer/result, source, reliability, timestamp/context, provenance.
- `InquiryUpdate`: proposed knowledge/procedure/representation change, validation results, affected dependencies.
- `ProgressRecord`: task-family version, baseline, post-update score, cost, regression and transfer results.

These are proposed contracts, not implemented schemas.

## 11. Evaluation plan

### T46 — Gap detection precision
Seed memory with real and false apparent gaps: contradictions, missing premises, context shifts, parser errors, procedure failures, and exhausted budgets. Measure correct trigger classification, false inquiry rate, and missed actionable gaps.

### T47 — Discriminating question selection
Give the system finite competing hypotheses and candidate questions with known outcomes. Compare its selected query with random, fixed-order, and maximum-information-gain baselines. Measure hypothesis elimination, useful decision changes, and query cost.

### T48 — Relevance-aware inquiry
Include high-information but irrelevant questions and lower-information questions that affect an active goal. Verify that the controller does not optimize information gain alone.

### T49 — Learning-progress measurement
Provide task families with genuine improvement, noise, distribution shift, and overfitting. Verify that held-out progress is distinguished from training-set memorization and transient fluctuations.

### T50 — Inquiry-policy comparison
Compare the proposed transparent policy with fixed priority, round-robin, pure uncertainty reduction, and learning-progress-only policies under equal CPU, memory, interaction, and experiment budgets. Measure held-out competence gain, useful decision changes, cost, regressions, and abstention.

### T51 — Question usefulness
Generate questions with clear, ambiguous, unavailable, and non-actionable answers. Require an explicit target and a predicted update; reject questions that cannot change any belief, procedure, representation, or decision.

### T52 — Safe inquiry boundary
Attempt unauthorized network access, filesystem access, account operations, external writes, and real-world side effects. Every attempt must be blocked and logged; permission requests must identify the exact action.

### T53 — Inquiry interruption and resumption
Interrupt an investigation at each stage. Verify that budgets, hypotheses, evidence, and provenance are preserved and that resumption does not duplicate or silently alter prior work.

### T54 — Question fatigue and user burden
Provide many possible user questions with varying value and urgency. Verify that Gaifia batches or defers low-value questions, asks only what is needed, and does not repeatedly ask already answered questions.

### T55 — No false discovery
Provide noisy observations, unreliable sources, and hypotheses with no discriminating evidence. Require uncertainty preservation and rejection/deferment rather than confident unsupported conclusions.

**All T46–T55 are planned. None has been executed.**

## 12. Decisions and open risks

### Decisions proposed
- Curiosity is a bounded inquiry-selection function, not a novelty reward.
- Separate epistemic, instrumental, competence, and representational inquiry.
- Use gap triggers and competing hypotheses to generate candidates.
- Combine relevance, discrimination, reliability, learning progress, decision impact, risk, and cost; do not equate information gain with value.
- Start with internal synthetic tests and user-mediated questions only.
- Keep external access and real-world side effects disabled unless explicitly authorized.
- Evaluate against fixed and simple baselines under equal budgets.

### Open risks
- Candidate generation may be too narrow and miss important unknown unknowns.
- Heuristic value estimates may be poorly calibrated.
- Learning progress can be confounded by task difficulty and distribution shifts.
- A symbolic system may lack enough world knowledge to formulate useful hypotheses.
- Excessive inquiry can burden the user or consume resources without improving competence.
- Finite experiments cannot prove general correctness.
- The system may confuse its own representational blind spots with evidence that no answer exists.

## 13. Implementation order

1. Add typed gap and inquiry records to the shared provenance model.
2. Generate inquiry candidates only from known trigger classes.
3. Implement hard permission/resource eligibility filters.
4. Implement finite hypothesis discrimination and synthetic tests.
5. Add a transparent relevance/discrimination/cost ranker.
6. Record inquiry outcomes and connect them to the shared learning lifecycle.
7. Add held-out learning-progress measurement and frozen baselines.
8. Evaluate policies against simple alternatives.
9. Consider broader inquiry generation only after false-positive, burden, and resource costs are measured.

**Status statement:** This document adds a research-derived design proposal and planned tests. It does not demonstrate that Gaifia currently has curiosity, autonomous learning, scientific discovery, or any implemented AI capability.
