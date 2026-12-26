# Resource-Bounded Development, Learning, and Execution Plan

**Date:** 2026-12-26  
**Status:** Research/design update; no Gaifia implementation or training run has occurred.  
**Scope:** Continue the existing unified cognitive architecture, DACS, persistent cognitive state, and on-the-job learning plan. This document evaluates GitHub Actions, Render, and Cloudflare as complementary infrastructure—not as interchangeable computers.

## 1. Executive decision

Use a **hybrid, portable, checkpointed development system**:

- **GitHub Actions:** finite CPU jobs for CI, reproducible experiments, dataset preparation, bounded batch-learning runs, benchmark/evaluation, and packaging. Treat each job as a disposable compute session.
- **Render Free:** optional always-available HTTP/API surface and small bounded interactive operations. Do not make it the primary batch-training engine.
- **Cloudflare D1 or Neon:** transactional structured cognitive state, indexes, job ledger, versions, and coordination metadata.
- **Cloudflare R2:** durable object storage for datasets, episode bundles, snapshots, exports, and larger artifacts.
- **Phone/laptop:** later portable inference runtime and optional local incremental learning.

This is an infrastructure hypothesis to validate. It does not establish that Gaifia can reach GPT-level capability, or that the free tiers provide enough total compute to train a general intelligence.

## 2. Clarify what “training” means for Gaifia

Gaifia's core is explicitly non-neural and must not depend on pretrained model weights or an external LLM. Therefore, the initial meaning of training is **developmental cognitive learning**, not gradient-based optimization of neural weights.

A learning run may:
1. ingest a bounded set of episodes or teaching examples;
2. interpret them into typed observations and candidate records;
3. compare them with existing concepts, rules, and procedures;
4. propose abstractions, relations, lexical constructions, or restricted-DSL procedures;
5. evaluate candidates against positive, negative, near-miss, and held-out cases;
6. commit accepted changes as versioned transactions;
7. record rejected/deferred candidates and the reason;
8. measure transfer, regression, resource cost, and retention.

A database write or a completed ingestion job is **not** by itself a successful learning result. A candidate must change useful competence and demonstrate transfer beyond memorized examples.

Keep three workloads distinct:
- **Online learning:** small updates triggered by interaction, correction, or new evidence.
- **Consolidation/development sessions:** larger but still bounded jobs that compare episodes, form abstractions, discover procedures, and run regression tests.
- **Inference:** use the current validated cognitive state to answer or solve a task.

A fourth, separate possibility—neural weight training—remains outside the selected core architecture. If ever researched, it must be labelled a separate experimental branch and cannot silently replace the non-neural design.

## 3. Provider capability assessment

### 3.1 GitHub Actions: best initial batch CPU laboratory

The repository is private and the account is GitHub Free. Current GitHub documentation lists standard Linux hosted runners for private repositories as 2 CPU, 8 GB RAM, and 14 GB SSD for `ubuntu-latest`; a smaller `ubuntu-slim` option is 1 CPU and 5 GB RAM. Private-repository usage consumes the plan's included compute allowance and may incur charges after the allowance. GitHub Free currently lists $12/month of included Actions compute usage; standard Linux 2-core usage is priced at $0.006/minute. Confirm billing settings before long runs. Public-repository unlimited-minutes rules do not apply to this private repository. Sources: [runner selection/specifications](https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job), [billing and usage](https://docs.github.com/en/actions/concepts/billing-and-usage), [included usage](https://docs.github.com/en/billing/reference/product-usage-included), [runner pricing](https://docs.github.com/en/billing/reference/actions-runner-pricing).

Important constraints:
- Each GitHub-hosted job gets a fresh runner instance; its local disk and RAM are temporary.
- Standard hosted jobs have a six-hour execution limit; a job that reaches the limit is terminated. Sources: [hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [Actions limits](https://docs.github.com/en/actions/reference/limits).
- Standard runners are CPU runners; do not assume a GPU is available. GitHub GPU larger runners are a separate paid larger-runner offering, not part of the normal free standard runner.
- Artifacts/caches have quotas and retention limits. Do not treat Actions artifacts as Gaifia's permanent cognitive database.
- A scheduled workflow is not a permanent machine. It starts a finite job, runs, saves outputs, and terminates.

**Use:** correctness CI, CPU profiling, synthetic task generation, deterministic bounded learning experiments, batch consolidation, held-out evaluation, and export packaging. For long experiments, split work into independently committed/resumable shards, each safely below the job limit.

### 3.2 Render Free: small service and interactive compute, not the main trainer

Render's Free web service is currently documented with 512 MB RAM and 0.1 CPU, ephemeral filesystem, and spin-down after 15 minutes without inbound traffic. Free instances can restart and are not intended for persistent background workers. Sources: [Render free services](https://render.com/docs/free), [Render free instance limits](https://render.com/docs/free#free-web-services).

**Use:** a lightweight API/control plane, status endpoint, request validation, small bounded reasoning/learning operations, and dispatching work to durable queues or external jobs. Do not schedule large batch learning inside a request and assume it will finish uninterrupted. Do not store authoritative cognitive state on its local filesystem.

Keeping a Render service awake by sending inbound requests only avoids the inactivity spin-down condition; it does not prevent maintenance, crashes, deployments, or infrastructure restarts, and it does not increase its CPU/RAM allocation.

### 3.3 Cloudflare Workers and Workflows: orchestration and I/O, not general training compute

Current Workers documentation lists Free-plan limits of 128 MB memory and 10 ms CPU time per request or Cron Trigger. Paid Workers can raise CPU time up to five minutes per request (subject to plan/configuration); network waiting is not counted as CPU time. Sources: [Workers limits](https://developers.cloudflare.com/workers/platform/limits/).

Cloudflare Workflows are useful for durable orchestration, retries, sleeps, waiting for events, and coordinating multi-step jobs. However, current Workflow limits list 10 ms compute per step on Free and 30 seconds by default/configurable up to five minutes on Paid; a Workflow is not a way to obtain an unrestricted CPU server. Sources: [Workflows limits](https://developers.cloudflare.com/workflows/reference/limits/).

**Use:** job scheduling/orchestration, retries, checkpoint coordination, API gateway, event intake, access control, and storage I/O. Avoid placing expensive symbolic search, large synthesis, or whole-corpus processing in a Free Worker step.

### 3.4 D1, Neon, and R2: persistence, not compute accelerators

D1/Neon can persist structured records and provide transactions; R2 can hold larger immutable or versioned objects. Their storage capacity does not become CPU or RAM. Every learning operation still needs a compute process and a bounded working set.

Initial storage split:
- Structured DB: canonical records, stable IDs, indexes, provenance, version pointers, job ledger, idempotency keys, and transaction state.
- R2: immutable episode batches, test corpora, large evidence bundles, snapshots, and export packages.
- Compute runner: loads only required partitions, performs bounded work, and writes proposed changes through transactional APIs.

Do not duplicate the same authoritative records across D1 and Neon at the start. Choose one primary transactional database after a small schema/query benchmark. R2 can be the object store independently.

## 4. Proposed end-to-end topology

```text
Phone / Laptop
   | interaction, correction, task
   v
Render API (optional lightweight ingress/control plane)
   | validate request; create durable job
   v
Primary DB (D1 OR Neon) <----> Cloudflare R2
   | job ledger / records         episode batches / snapshots / exports
   |
   +---- dispatch / scheduled trigger ----> GitHub Actions batch runner
                                             |
                                             | bounded load + learn + validate
                                             v
                                      candidate cognitive updates
                                             |
                                      transactional commit
                                             v
                                    Primary DB + R2 audit bundle
                                             |
                                      report / package artifact
                                             v
                                    Phone/laptop runtime later
```

GitHub Actions is not a continuously resident Gaifia process. Render is not the durable brain. The canonical cognitive state lives in the persistent data layer, and every compute environment is replaceable.

## 5. Resumable learning protocol

Represent each batch as a durable job with:
- `job_id`, input manifest hash, dataset/version references;
- learner/runtime version and configuration;
- deterministic seed where applicable;
- status: QUEUED, RUNNING, VALIDATING, COMMITTED, REJECTED, DEFERRED, INTERRUPTED;
- shard/cursor position and last completed unit;
- resource budget and measured usage;
- candidate IDs and validation report;
- idempotency key and commit version.

Processing protocol:
1. Claim a job with a lease/expiry, not a permanent lock.
2. Read a bounded input shard and only the required DACS partitions.
3. Produce candidates in a staging namespace; never mutate active knowledge directly.
4. Run structural, type, permission, resource, provenance, replay, counterexample, held-out, and regression checks appropriate to candidate type.
5. Commit all related records atomically in the primary DB, with a unique idempotency key and compare-and-swap on the expected active version.
6. Write immutable audit/evaluation bundles to R2; verify object hash and metadata.
7. Advance the job cursor only after successful commit.
8. On interruption, lease expiry, or runner termination, requeue the uncommitted shard. Reprocessing must be safe and must not duplicate effects.
9. On recovery, verify DB transaction status and referenced object hashes before continuing.

**Important:** object storage and a relational database do not share one atomic transaction. Use a staged protocol: upload immutable objects first, verify them, then commit database references; orphaned objects can be garbage-collected later. Never commit a DB pointer to an object that has not been verified.

## 6. Reduce the learning workload without reducing the learning standard

The goal is not to do less validation. It is to avoid repeating unnecessary computation.

Adopt:
- delta/incremental evaluation instead of recomputing the entire knowledge closure;
- dependency indexes so only affected conclusions are reconsidered;
- bounded candidate generation and reuse-first synthesis;
- DACS partitions so only relevant resources are loaded;
- deterministic memoization keyed by exact input, procedure, and knowledge versions;
- stratified replay: cheap structural checks first, expensive held-out tests later;
- deduplicated immutable episode batches;
- periodic consolidation instead of rebuilding all abstractions after every interaction;
- anytime algorithms that return a valid partial result and resume later;
- explicit budgets for CPU, wall time, RAM, candidates, graph operations, DSL size, tests, and I/O.

Do not use lossy compression, dropping counterexamples, or skipping held-out tests merely to fit the free tier. A smaller but honest capability is preferable to an unvalidated one.

## 7. What should be trained where?

| Workload | Initial location | Why |
|---|---|---|
| Unit/invariant tests | GitHub Actions | Reproducible CPU CI |
| Small P0 reasoning tests | GitHub Actions | More RAM/CPU than Render Free |
| Bounded concept/procedure induction | GitHub Actions | Finite batch, measurable budget |
| Long-running learning session | Sharded GitHub Actions jobs | Each shard checkpointed; no permanent process assumed |
| Interactive request handling | Render or local runtime | Small bounded request/response |
| Workflow scheduling/retries | Cloudflare Workflows or GitHub schedule/dispatch | Orchestration, not heavy computation |
| Canonical structured memory | D1 or Neon | Durable transactions |
| Large archives and snapshots | R2 | Object storage |
| Final inference | Phone/laptop first target | Portable local runtime |
| On-device incremental learning | Phone/laptop, later | Must be measured on actual target hardware |

## 8. Training/inference portability contract

The runtime must not depend on GitHub Actions, Render, or Cloudflare-specific execution semantics. Define stable interfaces:
- `CognitiveStore`: read/write canonical versioned records;
- `ObjectStore`: immutable blob put/get/hash verification;
- `JobLedger`: claim, heartbeat, checkpoint, commit, retry;
- `ResourceBudget`: CPU/steps/time/RAM/I/O/candidate limits;
- `LearningEngine`: pure or staged transformation from state + episode batch to candidates;
- `CandidateValidator`: type-specific validation and held-out evaluation;
- `InferenceRuntime`: read-only or explicitly scoped cognitive-state access;
- `StateExporter/Importer`: portable, versioned package with schema migrations and integrity manifest.

A packaged Gaifia release must include runtime code, schema/version metadata, validated cognitive state, required indexes or rebuild instructions, procedure dependencies, and integrity hashes. A raw database dump alone is not a functional AI package.

## 9. Experimental programme and gates

### R0 — Infrastructure truth probe
Create a tiny benchmark job that records runner type, CPU count, RAM limit/peak RSS, available disk, wall time, and artifact persistence behavior. Confirm private-repository billing/usage before scaling. No AI learning claims.

### R1 — P0 kernel microbenchmarks
After P0 exists, measure unification, indexed rule matching, delta evaluation, proof-trace creation, dependency invalidation, and bounded stop behavior.

### R2 — Learning microbenchmarks
Measure incremental concept update, relational candidate generation, procedure synthesis, validation cost, and held-out transfer. Compare full recomputation vs delta processing and full-load vs DACS selective loading.

### R3 — Restart and durability tests
Terminate a runner at controlled points: before staging, during candidate generation, after object upload, during DB transaction, after commit but before job acknowledgement. Verify exactly-once *effects* through idempotency, not an assumption of exactly-once execution. Compare restored state with the last committed version.

### R4 — Resource scaling
Scale episode count, concept count, rule count, dependency fan-out, candidate count, and shard size. Record peak RSS, CPU seconds, I/O bytes, DB operations, latency, and throughput. Test memory as a function of active working set, not just total stored corpus size.

### R5 — Transfer and competence
Use held-out task families and changed surface vocabulary. Compare:
- stored-answer/retrieval baseline;
- fixed primitive reasoning;
- incremental learner;
- incremental learner + validated acquired procedure;
- full recomputation baseline.
Report accuracy, coverage, false generalization, abstention, regression, and cost. Do not treat training-set fit as intelligence.

### R6 — Cross-provider parity
Run the same deterministic workload locally, on GitHub Actions, and (where feasible) on Render. Results must match semantically within declared deterministic tolerances. Provider-specific adapters may change I/O and budgets, not cognitive semantics.

### R7 — Package and local inference
Export a validated state, import it on a clean machine, run the same held-out inference suite offline, and verify that no cloud dependency is required for basic inference. Then measure on the actual Android/laptop target.

No gate is passed by writing this plan. A gate passes only when code, logs, resource measurements, and reproducible outputs are committed.

## 10. Immediate implementation order

1. Finalize the canonical data schema and transaction protocol.
2. Implement G0 trusted substrate and P0 reasoning locally.
3. Add unit tests and GitHub Actions CI when executable tests exist.
4. Add infrastructure probe and machine-readable benchmark artifacts.
5. Implement durable job ledger, staging namespace, idempotency, and restart recovery.
6. Implement one bounded learning task end-to-end.
7. Compare full recomputation, incremental update, and DACS loading under equal budgets.
8. Only after measured bottlenecks, decide whether Render should run any learning workload or only serve ingress.
9. Implement portable export/import and local inference.

## 11. Risks and explicit non-claims

- Small symbolic systems can still suffer combinatorial search, expensive language interpretation, and weak generalization.
- More persistent storage does not create more RAM/CPU.
- More Actions jobs create more total available job time only within billing, concurrency, policy, and job-duration limits; they do not create one shared RAM pool.
- Splitting work can add serialization, I/O, and coordination overhead. Benchmark whether sharding actually helps.
- Cloudflare Workers Free CPU limits are too small for substantial symbolic synthesis; use them for orchestration and I/O.
- GitHub Actions runners are ephemeral and billed/limited according to repository visibility and plan.
- Render Free is too constrained to be assumed the primary trainer.
- A low-resource implementation is not automatically intelligent. Generalization, transfer, robustness, and language competence remain open research challenges.
- No training run, capability benchmark, or resource benchmark has been performed as part of this document.

## 12. References checked 2026-12-26

- GitHub, *Choosing the runner for a job*: https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job
- GitHub, *Billing and usage*: https://docs.github.com/en/actions/concepts/billing-and-usage
- GitHub, *Actions limits*: https://docs.github.com/en/actions/reference/limits
- GitHub, *Product usage included with each plan*: https://docs.github.com/en/billing/reference/product-usage-included
- GitHub, *Actions runner pricing*: https://docs.github.com/en/billing/reference/actions-runner-pricing
- Cloudflare, *Workers limits*: https://developers.cloudflare.com/workers/platform/limits/
- Cloudflare, *Workflows limits*: https://developers.cloudflare.com/workflows/reference/limits/
- Render, *Free*: https://render.com/docs/free
- Render, *Free web services*: https://render.com/docs/free#free-web-services


## 15. First GitHub-hosted runner probe — observed 2026-12-26

The committed workflow `.github/workflows/gaifia-infra-probe.yml` ran successfully on GitHub Actions.

- Workflow run: [52006253808](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52006253808)
- Trigger commit: `3f77dc580d9efa2e0edc8a985bdbe98c0cb2d909`
- Job: `probe`, completed successfully.
- Runner OS/image: Ubuntu 26.04, x86_64.
- Visible CPU count: 2.
- `/proc/meminfo` reported MemTotal = 8,316,989,440 bytes (about 7.74 GiB) and MemAvailable = 7,105,949,696 bytes (about 6.62 GiB) at the instant sampled.
- Root filesystem: 76,878,503,936 bytes total; 14,085,890,048 bytes free (about 13.12 GiB) at the instant sampled.
- cgroup v2 CPU/memory limit files were not readable at the paths queried; the probe therefore did not establish a hard cgroup quota.
- A 587-byte JSON artifact named `gaifia-runner-resource-probe` was uploaded with seven-day retention.

**Interpretation:** This confirms that this particular standard hosted runner exposed two CPUs and approximately 8 GiB of reported system memory, with approximately 14 GB of free root filesystem space during the probe. It does not prove a dedicated 8 GB memory entitlement, sustained throughput, free-tier remaining allowance, or training capacity. This was a short infrastructure measurement only; no Gaifia code, dataset, learning algorithm, or intelligence benchmark ran. Repeat measurements during real workloads and inspect process peak RSS before setting job budgets.
