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

## Closeout status update — 2027-01-01

- Batch 1 provider pinning, bounded intake, source adapters and the G83-to-G67 orchestration boundary exist in code. The boundary deliberately refuses to launch unless a builder supplies real learner-backed episodes and all six D0-D5 runners. It is not a complete usable curriculum by itself. GSM8K is restricted to explicit arithmetic equations; MBPP is static AST-shape analysis only, not program correctness or programming mastery.
- Batch 2 item 4 now includes desktop process locking, manifest-bound monotonic run checkpoints, Android app-private process locking, checkpoint-safe service controls, and the normal/thermal cadence policy. This is implemented in code but awaits fresh CI and physical-device verification; desktop and Android still do not share one fully unified campaign coordinator.
- Batch 2 item 5 remains open: G85 executes the current G58/G59 D0 path but blocks promotion until independent calibration, held-out acquisition and compositional-transfer evidence exist. G67 is a transactional D0-D5 coordinator, but real registered D0-D5 stage runners and learner-backed data construction are not yet supplied or wired to the Android service.
- Batch 2 item 6 is only a synthetic arithmetic pilot profile. It is not the requested broad provider-data launch profile. Real immutable dataset revisions, licences, source-family splits, modality-aligned audio/video annotations and independent evaluator pins must be reviewed and frozen before a broad campaign can launch.

Do not treat a successful training-service start, a provider batch, a staged manifest, or a pilot profile as proof that the requested broad training campaign has launched or acquired the target capabilities.


### Direct implementation update — 2027-01-01
- G85 now has a narrow, fail-closed G67 D0 adapter (`gaifia/g67_d0_adapter.py`, mirrored to Android). It verifies stage/split identity and carries only the genuine G85 gate result. It explicitly blocks promotion while the candidate snapshot remains isolated and non-exportable.
- G67 resumable progress dataclass import corrected in all three source copies.
- D1-D5 real runner integration, candidate-state handoff, provider-to-learner domain breadth, and CI/device qualification remain unfinished. No full developmental training run has been launched.


### G67 concrete D1-D5 runner adapters — 2027-01-01
- Added `gaifia/g67_d1_d2_adapters.py` (root and Android mirrors). D1 adapter invokes G60 guided-training callback and the actual G61 held-out dialogue evaluator; D2 invokes G63 human-preference ranker training and held-out evaluation; D3 invokes G64 hard-gated post-training evaluation; D4 invokes G65 new-skill/replay evaluation with rollback and resource checks; D5 accepts only typed sealed cross-domain qualification evidence. Every stage requires an explicit workload/snapshot callback; no fake dataset, default pass, or auto-generated evaluator exists.
- Added `assemble_d0_d5_runner_registry`, which requires six explicit callbacks and returns the exact G67 stage mapping. D0 is still supplied through the separate G85 adapter.
- Added root and Android asset tests for D5 evidence handling and complete registry requirements.
- These are execution adapters, not a ready-made complete training campaign: reviewed workload providers, durable candidate-state snapshots, real modality-specific datasets and actual D5 evaluator still must be supplied. G68 independent human Ed25519 release attestation remains a separate release gate.


### Multidomain and modality-aligned intake expansion — 2027-01-01

- G77 now registers typed provider records for factual/text comprehension, dialogue response, narrative structure, poetry analysis, audio transcription with an explicit audio asset plus timestamped text segments, video understanding with explicit video/frame assets plus timestamped speech annotations, and Chromium extraction workflows with ordered tool steps, parameters, expected outputs, constraints, error cases and result handling.
- G81 now accepts the explicit `gaifia_typed_v1` source format. It preserves supplied experience IDs, source-family group IDs, asset references and annotations; it rejects missing IDs or unstructured labels rather than inventing supervision.
- Root and Android Python/assets mirrors and regression fixtures were updated. These contracts ensure source records are genuinely modality-aligned; they do not themselves implement audio/video perception, a Chromium tool executor, or learner mastery. Actual reviewed provider datasets, media asset accessibility, modality-specific learners, and held-out evaluations remain required before training can claim these capabilities.
- Audio/video examples must include the actual source media reference, not transcript-only substitutes. Chromium workflow examples teach procedure/parameter/error/result handling and must be paired with execution traces and outcome checks by a real learner.


### Durable D0 snapshot handoff — 2027-01-02
G85 now supports an explicitly named, non-overwriting quarantine file for its candidate cognitive snapshot. G67 validates the persisted bytes and snapshot envelope before it can offer the candidate digest to the coordinator. This removes the prior temporary-directory-only limitation, but does not solve the separate independent-calibration, compositional-transfer or held-out-acquisition D0 gate requirements, and it does not by itself wire a durable candidate importer into the Android campaign.
