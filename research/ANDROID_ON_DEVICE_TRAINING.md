# Android on-device training application

**Branch:** `phone-full-training`  
**Target:** Realme Note 60x, Android 16, arm64-v8a, 4 GB RAM  
**Training location:** Android device only. GitHub Actions is used only to compile and publish the APK artifact; it never runs a training episode.

## Runtime decision

The app uses a native Kotlin Android shell and embeds the repository's Python cognitive package with Chaquopy. This avoids reimplementing the existing G0–G39 research engines in a second language and keeps the same symbolic algorithms on the phone. The APK targets arm64-v8a only and bundles the Gaifia Python source package plus the existing engine regression suite.

No model weights, Transformer, neural MoE, Mamba, external LLM, or remote inference endpoint is part of the runtime.

## On-device execution

- A foreground Android service owns training and displays a persistent notification.
- A partial wake lock keeps the CPU available while an explicitly started training session runs.
- Training advances one durable episode at a time through the G27 restart-safe session runner.
- Cognitive state, the session journal, and append-only metrics live in app-private storage.
- Pause occurs at an episode boundary. A subsequent start resumes from the validated journal.
- CPU time and Python heap use are recorded. The learner's existing step, candidate, record, depth and wall-time budgets remain enforced.
- The initial app uses one sequential worker path. It does not create independent agents or concurrent expert models.
- DACS is included as a bounded cold/warm/hot resource residency manager. The metadata catalogue is separate from payloads; warm and hot caches are evictable, while cold files remain durable.
- Hugging Face integration initially performs metadata discovery only. A token, if supplied, is encrypted with Android Keystore and is not written to logs or source control.
- Export produces a portable cognitive-state archive. Runtime source remains in the APK/repository and is not falsely represented as part of the state archive.

## Existing executable learning adapters wired into the first phone curriculum

The first local manifest exercises the adapters which already have an end-to-end learning lifecycle:

1. Binary integer arithmetic induction with disjoint held-out validation and post-restart replay.
2. N-ary integer expression induction with held-out validation and post-restart replay.
3. Typed relational chain induction with positive/negative examples and entity-disjoint validation.
4. Connected branching relational induction with positive/negative examples and entity-disjoint validation.

The app also exposes the existing controlled-language parser for provisional human teaching, persistent cognitive storage, evidence-gated memory consolidation, DACS status, and an on-device regression runner.

## Full blueprint gate policy

The Android app presents the G0–G6 blueprint gates as the qualification framework. A completed curriculum file is not equivalent to passing all gates. In particular, the current executable episode adapters do **not** yet constitute complete learning adapters for general English, programming, physics, chemistry, biology, history, economics, or cross-domain transfer. Those tracks are explicitly marked `adapter_required` in the machine-readable phone curriculum and must not be marked complete merely because their source data was downloaded.

The next implementation work is to add and independently test the missing adapters, then connect them to the same shared state, DACS, provenance, resource budget, held-out validation, consolidation, and rollback lifecycle. Ingestion alone must never be counted as training or understanding.

## Build

The Android workflow compiles a debug APK for arm64-v8a and uploads it as a workflow artifact. This is build infrastructure only; no workflow invokes the training engine.
