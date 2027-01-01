# Training expansion — two implementation batches

The six implementation areas are split evenly. Batch 1 is the first three
items; Batch 2 completes the remaining three. This plan describes implementation
scope, not evidence of acquired broad competence.

## Batch 1 — data-to-curriculum foundation (G81–G83)

1. Real dataset intake: immutable revision verification, provider licence and
   access checks, explicit review, bounded page streaming, resumable cursor and
   no full-corpus download.
2. Dataset-to-experience adapters: source-specific conversion for supported
   raw datasets into registered typed experiences, stable IDs and genuine
   source-family groups, strict validation, provenance and rejection of
   unsupported records.
3. Full curriculum orchestration: bind accepted provider records to a pinned
   split and learner-backed curriculum manifest; run D0–D5 sequentially through
   the existing staged coordinator, requiring every stage runner, held-out
   gates and transactional candidate promotion.

Current source adapters are deliberately narrow: GSM8K rows are accepted only
when the answer contains an explicit, arithmetically consistent binary
addition/multiplication equation; MBPP rows become static Python AST-shape
tasks using reference source code, which is never executed. No general prose
understanding, program correctness, science or cross-domain mastery is claimed.
The curriculum builder must provide real registered learner episodes; missing
learners or stages must block launch.

## Batch 2 — operational training and launch (G84–G86)

4. Unify Android and desktop/CPU training controls around the same run contract,
   with durable checkpoints, restart recovery, process/run locking, resource
   budgets, progress/status and cancellation semantics.
5. Complete real training lifecycle integration: connect the registered
   domain-specific learners to acquisition, guided competence, preference and
   judgement, alignment, continual replay/consolidation, held-out evaluation,
   rollback and per-stage evidence. Unsupported domains remain blocked.
6. Produce the reproducible 7pm launch profile: pinned source revisions and
   licences, dataset/config/split manifests, seeds, adapter and learner versions,
   exact command, storage/CPU/RAM/time budgets, checkpoint destination and
   restart procedure.

Batch 2 must distinguish (a) training machinery ready to run, (b) capabilities
actually acquired and independently evaluated, and (c) production release
qualification. These are separate outcomes.

## Blueprint gaps carried forward

The framework describes lexical/semantic acquisition, causal and scientific
reasoning, programming procedure learning, cross-domain transfer, calibration,
preference development, alignment, continual learning and independent
qualification. Existing implementation does not establish all of these.
Broad raw-language learning, robust semantic representations, independently
verified source answers, executable-but-safe programming validation, calibrated
uncertainty, real multi-domain learner coverage, independent evaluator
provisioning and target-phone endurance remain open. A dataset adapter does not
create a learner; every capability needs a registered learner and held-out
evidence.


# Batch 2 implementation record — G85/G86

## G85 — operational run control
- Added one local-filesystem process lock shared by desktop/CPU and Android training entry points.
- A live owner blocks a second process; a dead PID is recoverable after process termination. Lock ownership uses a random token so a stale worker cannot remove a successor's lock.
- Added atomic, fsync-backed, SHA-256 checked run checkpoints bound to the exact manifest, source revision, learner/runtime version metadata, or dataset revision and episode manifest.
- Desktop launcher and Android built-in/external learner sessions now use the same process lock and durable run checkpoint contract.
- Android Training page exposes last checkpoint and report inspection.
- Android service is non-sticky: after OS process death, the owner explicitly resumes from the durable journal instead of Android silently restarting a potentially different run.
- Existing per-episode G27 journals remain authoritative for learning progress; the new run checkpoint is an operational index, not a substitute for G27 transactional state.

## G86 — launch profile
- Added launch_profile_2027-01-01.json with CPU-only/arm64 settings, sequential worker limit, memory/CPU/record/time budgets, provider streaming limits, data governance requirements, checkpoint policy, resume steps and exact desktop/Android launch commands.
- The profile intentionally blocks provider launch until the owner supplies exact immutable dataset revision, config, split, licence, review, split-manifest digest, learner/evaluator versions and seed.
- Full remote corpora are never included in the checkpoint or launch profile.

## Boundaries
- Current registered learner coverage is limited to arithmetic, n-ary integer expressions, relational chain/branching, controlled-language construction and static Python structure adapters. The latter two do not establish general language or program correctness.
- D0-D5 coordinator requires genuine stage runners, held-out gate evidence and transactional candidate promotion. Missing domain learners/stage runners remain blocked; no synthetic stage results are generated.
- This change qualifies operational locking/checkpoint/status mechanics. It does not itself prove broad capability acquisition, independent evaluation, target-phone endurance, or production signing.
