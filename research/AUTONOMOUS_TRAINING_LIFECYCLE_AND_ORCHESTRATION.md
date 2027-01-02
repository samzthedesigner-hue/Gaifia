# Autonomous Training Lifecycle, Monitoring and Orchestration

**Status:** Post-blueprint engineering specification; research/design only until implemented and qualified.  
**Date:** 2027-01-01  
**Purpose:** Specify an unattended, resumable, evidence-driven Gaifia training programme and distinguish conventional model-training stages from Gaifia-native developmental learning.

## 1. Non-negotiable design boundaries

Gaifia remains a native, non-Transformer cognitive system. This document studies conventional model lifecycle practices as operational references; it does not authorize a Transformer, BERT, next-token objective, MoE, Mamba, downloaded pretrained weights, external LLM core, or an external-AI teacher/curation pipeline.

The training controller must be autonomous after the owner explicitly starts a validated training campaign. It must not require routine manual parameter adjustment, stage advancement, checkpoint handling, or restart intervention. It must not silently bypass failed gates, change the approved dataset scope, or promote an unqualified candidate.

The mandatory normal cadence is **40 minutes active training / 20 minutes rest**. When Android reports thermal throttling, the service must checkpoint at the current bounded-episode boundary, suspend for **25 minutes**, then resume the same stage and saved cursor in thermal-recovery mode. Thermal-recovery mode repeats **45 minutes active training / 20 minutes rest** until another thermal event triggers a fresh 25-minute recovery. The thermal mode remains active after the first recovery event; it does not silently revert to 40/20. These are wall-clock work/rest policies, not claims that the intervals are universally optimal for every device. Battery, memory, storage, and stability safeguards may extend rest or pause training; they may never shorten mandatory rest.

The training pipeline is not a single loss-minimization loop. Gaifia's native cognitive learners may not have differentiable scalar losses. Record objective-specific losses only where the actual learner defines them; otherwise report meaningful acquisition, validation, transfer, retention, calibration, correction, stability and resource metrics. Never invent a loss curve for a non-gradient learner.

## 2. Lifecycle: conventional stages and Gaifia-native equivalents

| Conventional model lifecycle | Conventional purpose | Gaifia-native interpretation |
|---|---|---|
| Data preparation and pre-training | Learn broad statistical/representational foundations from large corpora | Governed foundational acquisition across concepts, relations, language constructions, facts, procedures and experiences. No next-token pretraining requirement. |
| Supervised fine-tuning (SFT) | Learn task/instruction formats from curated input-target examples | Task and instruction competence acquisition using validated demonstrations, typed tasks, examples and outcomes. |
| Preference tuning / RLHF / DPO | Improve behaviour against preference judgements | Native preference, judgement and policy learning from provenance-bearing comparisons and outcome evidence. RLHF is not mandatory; do not invent a reward model or use external AI raters. |
| Tool-use / agent training | Learn tool selection, sequencing and recovery | Learn procedural affordances, preconditions, arguments, permissions, sequencing, error recovery and result validation for approved tools. |
| Safety and robustness tuning | Resist misuse, attacks and distribution shifts | Protected instruction hierarchy, trust provenance, poisoning resistance, permission enforcement, adversarial practice and rollback. |
| Continual learning | Adapt after release | Lifelong Learn → Unlearn → Relearn → Consolidate → Apply → Monitor with replay, anti-forgetting checks and versioned state. |
| Export and deployment | Produce a stable inference artifact | Compact native GAF packaging, integrity/compatibility verification, selective materialization and offline runtime qualification. |

These stages are logical gates, not a requirement to imitate a Transformer training stack. A stage may use more than one native learner and can be repeated when evidence requires it.

## 3. Automated campaign state machine

Required durable states:

1. **CONFIGURED** — owner has selected campaign scope, approved schedule, dataset policy, device/resource ceilings and stop conditions.
2. **PREFLIGHT** — verify storage headroom, checkpoint destination, dataset revisions/licences/provenance, schema compatibility, split isolation, learner availability, evaluator availability, runtime integrity and schedule validity.
3. **INITIALIZED** — create or restore the campaign manifest and exact learner state.
4. **ACQUISITION** — execute the current curriculum stage in bounded 40-minute work bursts.
5. **REST** — enforce the 20-minute mandatory rest; no training computation. Lightweight integrity/status checks may run only if they do not defeat the rest policy or consume material resources.
6. **EVALUATION** — run scheduled validation, held-out, transfer, calibration, anti-forgetting and safety tests. Evaluation time is accounted for separately from active training; it must not be hidden inside the 40-minute training budget.
7. **ADAPTATION** — adjust only approved, learner-supported parameters using bounded evidence-based search; record the reason and candidate values.
8. **CHECKPOINTED** — commit an atomic, verified checkpoint and append-only event record.
9. **STAGE_GATE** — pass, repeat, remediate, rollback or block according to predeclared thresholds.
10. **NEXT_STAGE** — advance automatically only when all mandatory gates pass.
11. **PRODUCTION_CANDIDATE** — freeze a candidate and run the complete production qualification suite.
12. **PRODUCTION_READY** — only after every mandatory gate passes and the exact packaged artifact is verified.
13. **PAUSED / RECOVERY / FAILED_SAFE** — durable states for schedule closure, user pause, device interruption, corruption, resource exhaustion, evaluator failure or integrity mismatch.

Every transition must be journaled with campaign ID, stage, learner, dataset revision, curriculum manifest, configuration hash, code/runtime version, previous state, new state, timestamp, reason and evidence references.

## 4. Training telemetry and progress monitoring

### 4.1 Objective and learner metrics

For a differentiable auxiliary learner, capture:
- training loss and component losses;
- validation loss on a separate validation split;
- gradient norm and non-finite gradient counts;
- learning rate and optimizer state summaries;
- update magnitude, parameter norm and numerical stability;
- throughput, examples/tokens/frames processed as appropriate.

For Gaifia-native cognitive learners, capture only metrics that correspond to the learner's actual objective:
- accepted, provisional, rejected and disputed acquisitions;
- validated recall / application success;
- held-out task performance and compositional transfer;
- cross-domain transfer where the task supports it;
- calibration, confidence-error relationship and abstention quality;
- correction/unlearning success and time to correct;
- retention after elapsed time, restart and checkpoint restore;
- anti-forgetting regression and interference;
- procedure execution success, error recovery and tool-result validation;
- evidence diversity, provenance completeness and contradiction handling;
- learning efficiency: validated improvement per record, episode, compute minute and byte.

Never use training recall alone as evidence of generalization. Never count a retrieved row, accepted input, completed epoch or accumulated record count as proof of competence.

### 4.2 Operational metrics

Continuously record:
- wall-clock active training and rest time;
- CPU utilization, process RSS/peak RSS, memory pressure and OOM events;
- available storage, write rate, checkpoint size and I/O failures;
- battery state/temperature where the platform exposes it;
- device thermal status, throttling and sustained throughput;
- queue depth, data wait time, learner utilization and cancellation latency;
- checkpoint duration, recovery duration and replayed work;
- provider rate limits, network failures and bounded cache usage;
- worker crashes, retries, stage transitions and gate decisions.

The dashboard must distinguish training progress, evaluation progress, schedule progress and campaign progress. It must display the current 40/20 phase and next eligible training time.

### 4.3 Loss interpretation

Loss is diagnostic, not the final definition of intelligence. Track train/validation divergence, plateaus, spikes, NaNs, exploding/vanishing gradients where applicable, and objective-component imbalance. For native learners, define a stage-specific progress signal and explicit failure criteria instead of fabricating a scalar loss.

## 5. Autonomous parameter and policy adjustment

The controller may automatically adjust only parameters declared tunable by the active learner and bounded in the campaign policy. Examples, where applicable, include learning rate, batch/page size, curriculum difficulty, replay ratio, consolidation cadence, candidate breadth, evidence thresholds, and compute allocation.

Required controller:
1. Establish a baseline and current configuration hash.
2. Detect a measurable issue or opportunity using a declared signal.
3. Propose a bounded candidate adjustment.
4. Run a controlled evaluation or canary against the frozen baseline.
5. Accept only if required metrics improve or remain within declared non-inferiority limits and no safety/retention gate regresses.
6. Record parameter, old/new value, rationale, evidence, evaluator version and decision.
7. Roll back automatically on regression.

Use learner-specific strategies: bounded grid/random/Bayesian search for suitable numeric hyperparameters; deterministic rules for hard safety/resource constraints; curriculum scheduling for developmental learners; no generic optimizer applied to arbitrary cognitive structures. Avoid chasing noisy metrics, repeated overfitting to the validation set, and simultaneous uncontrolled changes. Use separate tuning and final held-out sets.

The controller cannot change architecture identity, remove safety gates, change approved data/licence scope, weaken held-out isolation, disable audit, or promote itself around a failed gate.

## 6. 40/20 burst-rest policy

- Active burst: **40 minutes** maximum continuous training.
- Mandatory rest: **20 minutes** after each completed active burst.
- No training is permitted during rest.
- Thermal/battery/memory safeguards can pause earlier or extend rest.
- A burst interrupted by a schedule boundary, OS termination or critical resource event is checkpointed at the latest safe transaction boundary. The next eligible window resumes from the last verified checkpoint; uncommitted work is replayed safely.
- If the process is interrupted during a rest period, persist the rest start/deadline. On restart, calculate remaining rest from monotonic/secure wall-clock evidence as available; clock anomalies fail safe and require a fresh full rest.
- Evaluation and checkpoint I/O must not be mislabeled as training. Heavy evaluation should have its own resource budget and may be scheduled in an allowed window; it must not violate rest or thermal constraints.
- No burst may be extended to “finish an epoch.” Save and stop at a safe boundary.

The scheduler must prevent overlapping workers from evading the 40/20 limit. One campaign-wide training clock governs all learners and subprocesses.

## 7. Scheduling windows within 24 hours

Support one or more recurring or dated allowed windows per local day, including:
- a single start/end interval;
- multiple disjoint intervals;
- selected weekdays;
- start/end dates;
- explicit timezone;
- overnight windows crossing midnight;
- exclusions/blackout dates;
- optional maximum campaign duration and automatic stop conditions.

Training may execute only inside an allowed window. The scheduler uses timezone-aware instants and handles daylight-saving transitions without duplicate or skipped training. For Nigeria/WAT this ordinarily means UTC+01:00, but the campaign must store an IANA timezone identifier rather than a fixed offset.

At a window close, stop at the next safe boundary and checkpoint. The 20-minute rest clock continues in real time even if the allowed window closes; training resumes only when both the rest deadline has passed and a new allowed window is open. If a window is too short to fit a useful burst, the controller may defer the burst rather than violate the cycle. A schedule edit is versioned and applies at a safe boundary.

## 8. Checkpoint, interruption and recovery contract

A recoverable training checkpoint must include, as applicable:
- native cognitive state and version history;
- learner-specific state and pending transaction identifiers;
- optimizer/scheduler state for gradient-based auxiliary learners;
- curriculum/stage position and exact record cursor;
- dataset IDs, immutable revisions, split manifests and licence/provenance digests;
- random seeds and deterministic execution metadata where supported;
- tunable parameter configuration and controller history;
- 40/20 cycle phase, active-burst start/elapsed time and rest deadline;
- scheduler timezone, window configuration/version and campaign state;
- code, schema, runtime and evaluator compatibility identifiers;
- metrics offsets, event-log sequence and integrity hashes.

Use write-to-temp → flush/fsync where supported → hash/verify → atomic rename/commit → update manifest. Keep a known-good prior checkpoint until the new one is verified. Never overwrite the only recoverable checkpoint. On restore, verify compatibility before mutating live state; reject partial, corrupt, stale or incompatible optimizer/learner state. Replay from the last committed cursor, with idempotency keys preventing duplicate durable learning. If an interruption occurs after learning but before cursor commit, reprocessing must be safe and deduplicated.

Test process kill, force-stop, battery loss, low storage, corrupted newest checkpoint, partial writes, clock changes, network loss, provider revision change, OS reboot, app upgrade and incompatible runtime. Recovery must either resume exactly from a verified state or enter a clear fail-safe state without silent data loss.

## 9. Data pipeline and curriculum governance

Provider-hosted datasets are primary where appropriate; app-contributed datasets are supplemental. Stream bounded records/pages and cache only what is needed. Do not download full corpora or pretrained weights. Pin immutable dataset revisions and record source, licence, collection time, transformation, schema, safety/privacy review and content digest.

Use disjoint train, validation, tuning and sealed test partitions. Prevent duplicate/group/entity leakage, near-duplicate leakage, label/target leakage and cross-split contamination. Keep sealed evaluation material unavailable to the learner and hyperparameter tuner. Dataset changes invalidate affected evidence and require requalification.

## 10. Stage gates and production readiness

A stage advances only when:
- its real learner and schema exist;
- input provenance/licence/safety checks pass;
- training/acquisition completes without integrity errors;
- held-out and transfer tests meet predeclared thresholds;
- calibration/abstention and contradiction handling meet thresholds where applicable;
- anti-forgetting and correction/unlearning tests pass;
- checkpoint restore and deterministic/replay safety pass;
- no mandatory safety, privacy, resource or security gate fails.

Production qualification additionally requires:
- complete capability matrix and independent sealed evaluation;
- security/adversarial and prompt-injection/tool-permission tests;
- reliability, recovery, concurrency and long-run endurance;
- CPU/Android resource, thermal, battery, storage and offline tests;
- exact package reconstruction and integrity checks;
- compatibility, migration, update and rollback tests;
- reproducible provenance, model/cognitive-state card and known-limitations report;
- no unresolved critical/high-severity defect.

“Production ready” means all declared gates passed on the exact release candidate. It does not mean a training loss reached a chosen number or a training job finished.

## 11. Evidence and reporting

Persist append-only machine-readable events and periodic human-readable summaries. Every report identifies the exact code revision, dataset revisions, learner versions, evaluation split, thresholds, device profile and checkpoint digest. Reports must show failed tests and limitations, not just aggregate scores. Never rewrite history when a candidate is rolled back.

## 12. Automation acceptance tests

Before unattended full training is enabled, demonstrate:
- 40/20 timing across multiple learners and process restarts; 25-minute thermal recovery and repeated 45/20 cycles across process restarts;
- all supported daily-window shapes, overnight windows, timezone and daylight-saving boundaries;
- no training outside allowed windows or during rest;
- safe boundary checkpoint at window closure;
- automatic parameter proposal, canary, acceptance and rollback;
- detection of loss divergence/NaNs for gradient learners and native-metric regressions for non-gradient learners;
- checkpoint integrity, compatibility rejection and exact resume;
- interrupted provider page replay without skipped or duplicate learning;
- stage gate blocks on missing learners/evaluators or contaminated splits;
- no user interaction needed for ordinary stage progression after campaign start;
- fail-safe pause and notification on unrecoverable integrity, safety or resource failures;
- final production candidate cannot bypass any required gate.

**Implementation update (2027-01-01):** The G86 controller now persists thermal mode, thermal-event count, 25-minute recovery deadline, 45/20 cadence selection, and an in-progress stage-progress payload across campaign checkpoints. The Android foreground service now detects Android thermal status at MODERATE or above, persists the 25-minute recovery deadline and cadence counters, releases its partial wake lock during mandatory rest, and resumes after the deadline. The controller passes its saved stage-progress payload back to the next bounded runner quantum. These changes are committed on `autonomous-training-lifecycle`; CI and representative-device timing/thermal behaviour are not yet verified. This does not establish that the complete autonomous campaign is wired into the Android service or that all learner stages are fully integrated.

**Disposition:** The rest of this document remains a design specification until each implementation item is integrated and qualified. Implementation and evidence must be tracked separately from this document.
