# First Training Pilot — Launch Contract

**Purpose:** establish a reproducible, bounded, restartable first training run. This is not a production deployment and does not claim that Gaifia is generally intelligent.

## What is being launched

The pilot feeds three small synthetic arithmetic experience cohorts (addition, subtraction, multiplication) into the existing G24 learning lifecycle through the G27 restart-safe session runner. Each episode has disjoint training and held-out validation input pairs. A candidate must fit training evidence, pass held-out validation, be durably promoted, and survive a reopened-store replay before it is counted as learned.

The pilot deliberately uses repository-authored synthetic examples. It does not download external datasets, use pretrained weights, or claim natural-language, causal, visual, or broad semantic learning. The purpose is to verify the end-to-end training machinery before expanding the curriculum.

## Reproducibility and integrity

- Python 3.12 and all test dependencies are pinned in `requirements-test.txt`.
- The curriculum is a versioned JSON manifest with explicit source, provenance, and CC0-1.0 license metadata.
- A canonical manifest digest, launch-profile digest, source revision, and Python version are frozen in `launch-lock.json`. The approved machine-readable profile is `curriculum/launch_profiles/cpu-first-pilot.json`.
- Resume refuses a changed manifest, code revision, interpreter version, or corrupted G27 session journal.
- The persistent cognitive store and session journal are separate atomic, digest-checked files.
- Each invocation is bounded by the versioned profile: 3 episodes, 500,000 steps, 10,000 candidates, 10,000 records, 240 seconds wall time, and a 384 MiB process address-space ceiling on the Linux runner. CPU time and peak resident memory are recorded.
- An append-only JSONL metrics journal and a per-run report record outcomes and checkpoint digests.
- A workflow artifact preserves the state and report for inspection. GitHub Actions cache is used only as a convenience for restoring the latest checkpoint; it is not the sole durable record.

## Launch procedure

1. Open the repository's **Actions → Gaifia first training pilot** workflow.
2. Run **workflow_dispatch** with `confirm_training=true`.
3. The approved profile runs at most 3 episodes per invocation and pins the 384 MiB memory limit. The workflow requires explicit confirmation before it starts training.
4. Inspect the artifact's `latest-training-report.json`, `training-metrics.jsonl`, cognitive store, and session journal.
5. If the run pauses, dispatch again with the same code revision, manifest and launch profile to resume from the last committed checkpoint. A changed profile or source revision blocks unsafe resume.

A workflow dispatch without explicit confirmation is blocked. The normal regression workflow remains separate from training.

## Pass criteria

- The frozen manifest and revision are accepted.
- The session journal advances at most three episodes per invocation, subject to the configured resource budgets.
- The store contains the source experience and validated procedure for every learned episode.
- The held-out validation and post-restart replay pass inside G24.
- A second invocation resumes from the durable cursor without repeating already committed episodes.
- The report includes resource use and SHA-256 digests for the memory and session journal.
- No invalid episode is silently counted as learned.

A paused run is a valid bounded checkpoint, not a failed training run. An episode that cannot be learned remains visible as not-learned/deferred and must not be reported as a capability.

## Important limitations

This first pilot verifies a narrow synthetic arithmetic learning path only. It does not establish the larger architecture's ability to learn from raw text, autonomously acquire real-world experience, invent arbitrary representations, integrate all memory systems, or transfer across genuinely independent domains. Those are future research gates. Do not describe a green workflow or three learned arithmetic procedures as proof of general intelligence.
