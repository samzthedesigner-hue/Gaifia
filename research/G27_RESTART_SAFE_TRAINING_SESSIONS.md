# G27 — Restart-safe bounded training sessions

**Date:** 2026-12-28  
**Status:** Implemented; verified in GitHub Actions run 131.

## Objective

Turn the G24/G26 narrow learning cycle into a resumable session that can advance over multiple invocations, survive process interruption, and refuse silent curriculum changes during a run.

## Implementation

- `gaifia/g27_training_session.py` accepts a fixed ordered episode manifest and stable session ID.
- It records the manifest digest, episode cursor, completed episode IDs, and learned/not-learned/deferred/invalid outcomes in a separate session journal.
- Journal writes use a temporary file, fsync, atomic replacement, and a SHA-256 integrity digest.
- `max_episodes` bounds work per invocation. A caller can stop and resume later with the same manifest.
- Resume rejects a changed manifest, changed session ID, mismatched episode count, corrupted journal, or a journal path that aliases the cognitive store.
- If a process stops after G24 has persisted the source experience but before induction finishes, G24 now verifies the exact experience payload and provenance and safely resumes instead of duplicating or overwriting it.
- If procedure promotion completed before the session cursor was advanced, G27 recognizes the durable procedure and records the episode as learned on resume.

## Verification

GitHub Actions run 131:
- 154 unit tests passed; zero failures.
- Session paused after one episode and resumed after reopening the persistent store.
- A simulated process interruption immediately after experience acquisition recovered without duplicate experience records.
- Changed manifests and corrupted journals were rejected.
- Zero-episode invocation did not advance the cursor.
- Re-running a completed session was idempotent.
- The bounded CI smoke experiment completed a two-episode session across two invocations.

Run: https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52314851824

## Boundaries and remaining work

G27 is a restart-safe session orchestrator over the existing fixed arithmetic grammar. It is not a new learning algorithm, neural-weight trainer, broad-domain curriculum engine, language learner, or general intelligence. It does not yet persist cumulative resource-budget usage, automatically discover/download datasets, schedule unattended indefinite runs, or measure CPU/RAM on low-end phones. The session manifest must be supplied again unchanged on resume.

The next critical work is expanding the experience representation and learning mechanism beyond predeclared arithmetic expressions, then evaluating genuinely new domains with held-out transfer and adverse evidence. A green CI run verifies the bounded implementation only.
