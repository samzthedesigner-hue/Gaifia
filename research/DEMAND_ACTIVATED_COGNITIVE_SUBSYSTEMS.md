# Demand-Activated Cognitive Architecture: Lazy Loading of Competence and Knowledge

**Status:** Implemented bounded DACS v2 in `gaifia/dacs.py`, mirrored into the Android runtime, with metadata-only selection, dependency-aware activation, integrity-checked lazy loading, cold/warm/hot residency, bounded JSONL streaming, access auditing, and acceptance tests. Full device-scale memory/latency benchmarks remain pending.  
**Applies to:** Gaifia's resource-bounded developmental symbolic cognitive system.  
**Purpose:** Borrow the useful systems principle behind sparse Mixture-of-Experts (MoE)—activate only what a task needs—without adopting MoE's neural experts, learned weight matrices, transformer layers, or backpropagation.

## 1. The distinction we must get right

There are three related but different ideas:

1. **Conditional computation / sparse activation:** decide which parts of a system should do work for the current input. In a conventional sparse MoE, a trained router selects a small number of neural experts.
2. **Lazy loading / demand paging:** keep components in persistent storage and load them into working memory only when required. This is a runtime and memory-management technique; it is not, by itself, a training method.
3. **Learning the routing policy:** improve the system's decisions about which components are useful. In neural MoE this is commonly learned during model training. In Gaifia it can initially be learned from validated task episodes, outcomes, corrections and resource measurements, without gradient descent.

These should not be conflated. A model may be trained to route sparsely but still load all expert weights into RAM/VRAM. Actual memory savings require an implementation that supports expert offloading, demand loading, caching and eviction. Recent MoE systems research explicitly studies this gap and the transfer latency it creates.

## 2. Proposed Gaifia principle

Adopt **Demand-Activated Cognitive Subsystems (DACS)**:

> For each task, activate the smallest sufficient set of cognitive capabilities and knowledge partitions; load only the required portions into the active workspace; retain the rest in persistent, indexed storage; and expand activation when evidence shows that the current selection is insufficient.

This is inspired by sparse conditional computation, but Gaifia's selectable units are not neural experts. They are typed symbolic and procedural resources, for example:

- lexical/constructional resources needed to interpret the input;
- concepts and relations relevant to the current subject;
- rules and inference procedures needed for the goal;
- mathematical or constraint-solving procedures when the task requires them;
- event, temporal, causal or process representations when relevant;
- validated learned procedures and meta-procedures;
- supporting episodes, evidence and counterexamples.

A single shared cognitive state and scheduler coordinate them. They are not independent agents or separate brains.

## 3. What is learned, and when?

### 3.1 Knowledge

Gaifia's knowledge is represented explicitly in its persistent cognitive store: concepts, propositions, relations, examples, exceptions, episodes, evidence and context. It is not required to be encoded into a giant fixed parameter tensor.

The system acquires knowledge through the existing learning lifecycle:

`experience -> interpretation -> candidate update -> validation -> consolidation`

After consolidation, knowledge can remain on disk or other persistent storage. It need not remain resident in RAM. At task time, the scheduler retrieves and activates relevant knowledge partitions.

### 3.2 Competence

Competence consists of validated procedures, inference operators, language constructions, representation transformations and strategy policies. A new competence is not accepted merely because it was proposed or used once. It must pass its type, safety, replay, counterexample, held-out transfer, regression and resource checks, as specified in the integrated architecture.

Validated procedures are persisted as versioned objects. They can be loaded on demand, suspended, replaced or rolled back.

### 3.3 Routing policy

The initial router should be deterministic and inspectable, not a neural gate. It uses:
- task type and explicit goal;
- lexical and semantic cues with uncertainty preserved;
- required input/output types and procedure preconditions;
- dependency links and provenance;
- past validated usefulness in comparable contexts;
- estimated load cost, memory footprint and expected latency;
- current cache residency and remaining resource budget.

Over time, Gaifia can learn better routing heuristics from successful and failed activations. This is **experience-based policy learning**, not neural MoE training. The learned policy is advisory: hard type, permission, safety and budget constraints always take precedence.

## 4. Three-level residency model

Use three logical residency levels. The first implementation may map them to ordinary files, an embedded database and RAM; it does not require specialized hardware.

| Level | Contents | Intended behavior |
|---|---|---|
| Persistent store (cold) | All durable knowledge, episodes, procedures, evidence, versions and indexes | Remains available without being fully loaded into RAM |
| Resident cache (warm) | Recently or predictably useful partitions, compact indexes and procedure metadata | Kept within a strict memory budget; evictable |
| Active workspace (hot) | The small set of concepts, evidence and procedures selected for the current task | Explicitly scoped to the task; released or consolidated at task end |

A metadata catalogue should be available without loading the full contents of every partition. It records stable IDs, types, topic/context keys, dependencies, version, size estimate, status, provenance pointer and access statistics.

Do not keep a duplicate full copy of the knowledge base in RAM. Load records by stable ID and bounded partition/page. Avoid a requirement for a vector database.

## 5. Partitioning and loading

Knowledge must be partitioned by meaningful, overlapping retrieval keys rather than forced into mutually exclusive subject folders. A record may be reachable through multiple indexes while having one canonical identity.

Candidate partition dimensions:
- concept and relation neighborhood;
- task/goal type;
- domain and subdomain (when supported by evidence);
- language construction or lexical family;
- procedure and its declared dependencies;
- temporal/context scope;
- evidence/provenance source.

### Loading sequence

1. Parse the task sufficiently to form a goal and typed requirements.
2. Query compact metadata indexes; do not scan or load the entire store.
3. Select a bounded initial set of candidate partitions and procedures.
4. Check status, version, scope, dependencies, permissions and estimated cost.
5. Load only the selected records into the active workspace.
6. Run the required procedure under the task budget.
7. If a missing premise, failed precondition, contradiction or representation gap appears, request another bounded partition or switch procedure.
8. Record what was loaded, why, what was used, what helped, what failed and the cost.
9. Release task-local data; update cache statistics; consolidate any newly validated learning separately.

A retrieval miss must not silently become a claim that the knowledge does not exist. Return an explicit incomplete/unknown state and, if permitted, perform a bounded second-stage search.

## 6. Activation is not the same as retrieval

The system should distinguish:
- **discoverability:** metadata indicates a potentially relevant resource exists;
- **loading:** the resource is brought into the resident/active memory tier;
- **activation:** a procedure or inference operator is actually executed;
- **use:** its output contributes to a result;
- **validation:** the contribution is checked against evidence and constraints.

A resource can be loaded but never executed. A procedure can be activated but rejected by validation. Access frequency alone must never promote a hypothesis into a fact or a procedure into trusted competence.

## 7. Cache policy and prefetching

Start with a transparent bounded cache, not a complicated learned predictor. Candidate policy features:
- recent use;
- repeated use in the same task family;
- dependency likelihood;
- load cost and size;
- probability of reuse;
- memory pressure;
- evidence that the resource is obsolete, disputed or context-specific.

Eviction must never delete durable knowledge. It only removes a resident copy. The persistent source remains authoritative.

A later prefetcher may predict likely next partitions from the current task state and procedure dependencies. Prefetch is speculative only: it must not execute speculative procedures, change beliefs, or override the scheduler's final choice. If the prediction is wrong, discard the prefetched resident copy safely.

Research on MoE offloading shows that loading only selected experts can still create a transfer bottleneck; prefetching and cache residency can reduce exposed loading latency, but routing consistency varies by model and workload. Gaifia must measure its own access locality rather than assume it.

## 8. Avoiding a hidden fixed-size intelligence bottleneck

DACS separates the size of the durable knowledge/competence store from the amount active for one task. The system can accumulate more validated concepts and procedures over time without loading all of them simultaneously.

This does **not** mean unlimited intelligence, free capacity or constant-time access. More stored knowledge increases indexing, maintenance, validation and search costs. A poor router can miss relevant knowledge; a poor partition scheme can fragment concepts; too many tiny partitions can create loading overhead. The architecture therefore needs bounded search, multi-stage retrieval, explicit uncertainty and measured trade-offs.

## 9. Failure modes and safeguards

| Failure mode | Safeguard |
|---|---|
| Router misses a relevant partition | Bounded expansion search; report incomplete; test recall on held-out task families |
| Router repeatedly selects popular but irrelevant resources | Evaluate usefulness by task outcome, not frequency alone |
| Cold-load latency dominates | Measure partition sizes and access locality; add bounded prefetch only when justified |
| Cache evicts a needed resource | Reload from persistent source; cache eviction is never knowledge deletion |
| Stale procedure remains cached | Version-check dependencies before activation |
| Conflicting partitions are loaded | Preserve context and provenance; invoke belief-revision workflow |
| Router learns a shortcut that harms transfer | Frozen baseline, held-out task families, regression tests and rollback |
| Over-partitioning creates fragmentation | Shared canonical IDs, cross-index links and consolidation checks |
| Prefetch consumes scarce memory/data | Strict byte/time budget; disable under pressure; no network fetch by default |

## 10. Implemented interfaces

The first deterministic implementation exposes:

- `DemandActivatedSubsystems.find(requirements, limit)`: metadata-only search by domain tags, task families, resource type, required IDs and scope. It does not read payloads.
- `DemandActivatedSubsystems.activate(task_id, requirements, max_resources, max_bytes)`: chooses a bounded candidate set, expands dependency closure, checks byte/resource limits, then loads only selected resources.
- `DemandActivatedSubsystems.load(resource_id, expected_version, scope)`: verifies immutable descriptor/version and SHA-256 before a cold read; subsequent accesses use bounded warm/hot residency.
- `DemandActivatedSubsystems.stream_lines(...)`: integrity-checks a cold JSONL resource and yields bounded lines without caching the payload.
- `DemandActivatedSubsystems.record_use(...)`: records use only for a resource loaded in the active task.
- `begin_task/end_task/stats`: scope and release task-local residency and report cache/resource metrics.
- `UnifiedCognitiveRuntime`: coordinates DACS activation, G40 plan selection, G37 execution/episode journaling, G38 workspace, G39 consolidation and optional proposal-only specialist workers under one shared budget.

The catalogue persists stable IDs, version, digest, size, resource type, scope, dependency links, status, domain tags, task families and priority. Access events record resource ID, task, version, action and byte count. The Android app uses the same Python DACS implementation.

The router remains deterministic and inspectable. It does not use neural gating, embeddings or vector search. It only activates host-registered resources; it cannot execute arbitrary downloaded code. The activation report distinguishes a retrieval miss from proof that knowledge does not exist.

## 11. Implementation status and remaining gates

- **D0 — Baseline measurements:** not yet benchmarked on representative phone/laptop hardware. The runtime exposes cache bytes, active bytes, CPU/RSS hooks and task-level resource counters for measurement.
- **D1 — Persistent catalogue:** implemented; metadata loads independently from payloads.
- **D2 — Explicit partitions:** implemented at descriptor level with stable IDs, versions, types, domains, task families, scopes and dependencies.
- **D3 — Demand loader:** implemented with dependency closure, byte/resource limits, SHA-256 verification and bounded JSONL streaming.
- **D4 — Active workspace:** implemented through task-scoped hot residency and the unified runtime; task resources are released at task completion.
- **D5 — Deterministic planner:** implemented through G40 and the unified runtime; the planner receives only trusted typed candidates.
- **D6 — Cache:** implemented with bounded warm/hot caches and cold-source preservation.
- **D7 — Adaptive routing:** intentionally not enabled. It requires a validated episode dataset, frozen baseline, held-out task families and rollback tests before policy adaptation is safe.
- **D8 — Prefetch:** intentionally not enabled. It should be added only if measured access locality justifies the extra memory and I/O cost.

Do not introduce a neural router, embeddings, a vector database, a distributed service or a complex cache predictor.

## 12. Required experiments and acceptance criteria

All values below are proposed test dimensions, not achieved results. Establish baselines before setting numeric pass thresholds.

- **Memory scaling:** increase persistent knowledge-store size while holding the active task constant; measure peak resident memory. It should track the loaded working set plus bounded indexes/cache, not the entire payload store.
- **Selective-load correctness:** compare answers and proof/evidence traces between full-load reference execution and demand-loaded execution on the same supported task set. They must match, or differences must be explicitly explained as incomplete retrieval.
- **Recall:** measure whether the planner loads all resources required by gold task traces; report missed-resource rate, not just average accuracy.
- **Transfer:** test newly learned procedures and concepts on held-out tasks; verify that routing selects them when relevant.
- **Cold/warm latency:** separately report catalogue lookup, disk load, cache hit and execution time.
- **Eviction/reload:** force cache pressure and verify that evicted durable knowledge can be reloaded without corruption or semantic change.
- **Version safety:** update a dependency and verify stale cached procedures cannot execute.
- **Budget compliance:** test hard caps for bytes, number of partitions, search depth, time and active procedures.
- **Adversarial routing:** create popular irrelevant partitions and rare essential partitions; ensure frequency does not dominate task relevance.
- **Low-resource test:** run on an ordinary CPU runner and, later, an 8 GB RAM target device; report actual peak memory and latency.

No numerical claim of memory savings or speedup is valid until these experiments run.

## 13. Research basis and limitations

- Sparse MoE uses a router to select only a subset of experts for computation. This is a useful analogy for conditional activation, but ordinary MoE implementations may still require the full expert pool to be resident; sparse compute does not automatically imply sparse memory residency. See IBM's overview of routing and the distinction between active parameters and total model parameters.
- Recent expert-offloading work studies the additional memory problem: selected experts may be loaded from host memory/storage, but transfer latency can become a bottleneck. Speculative prefetching and coordinated residency are active research directions.
- A 2026 ICLR study reports that local routing consistency varies across MoE models, warning against assuming that recently used experts will always be needed next.

References:
- Shazeer et al., *Outrageously Large Neural Networks: The Sparsely-Gated Mixture-of-Experts Layer* (2017): https://arxiv.org/abs/1701.06538
- IBM, *What is Mixture of Experts?*: https://www.ibm.com/think/topics/mixture-of-experts
- *Speculating Experts Accelerates Inference for Mixture-of-Experts* (2026): https://arxiv.org/abs/2603.19289
- *MoE-CORE: Coordinated Expert Offloading and Residency for Memory-Constrained MoE Inference* (2026): https://arxiv.org/abs/2610.01950
- *Not All Models Suit Expert Offloading: On Local Routing Consistency of Mixture-of-Experts Models* (ICLR 2026): https://openreview.net/pdf/e461bf4f82b93bbabb6b78655ea94d679b00ec11.pdf

## 14. Explicit non-claims

Gaifia now has a first executable DACS implementation: metadata-only selection, bounded lazy loading, dependency-aware activation, cold/warm/hot residency and task-scoped release. This is not a trained router, not neural MoE, and not proof of a measured speedup or memory reduction. No full-device memory/latency benchmark has yet been recorded. D7 adaptive routing and D8 prefetch remain gated on evidence. The architecture remains symbolic and resource-bounded.
