"""Reproducible, bounded entry point for Gaifia's first training pilot.

This runner intentionally launches only the currently implemented arithmetic
experience learner. It is a training-pipeline pilot, not a general-intelligence
claim or a broad-domain curriculum.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import tempfile
import time
import sys
try:
    import resource
except ImportError:  # pragma: no cover - non-POSIX local environments
    resource = None
from typing import Any

from .arithmetic_induction import ArithmeticExample
from .core import GaifiaError, Provenance, ResourceBudget, stable_digest
from .g26_learning_cohort import LearningEpisode
from .g27_training_session import run_training_session
from .persistent_store import PersistentCognitiveStore

SCHEMA = 1
DEFAULT_SESSION_ID = "gaifia-first-training-pilot-v1"


def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except Exception:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass
        raise


def load_manifest(path: str | os.PathLike[str]) -> tuple[dict[str, Any], tuple[LearningEpisode, ...], str]:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GaifiaError(f"cannot read curriculum manifest: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise GaifiaError("unsupported curriculum manifest schema")
    if raw.get("status") != "approved":
        raise GaifiaError("curriculum manifest is not approved")
    source = raw.get("source")
    if not isinstance(source, dict):
        raise GaifiaError("manifest source provenance is required")
    required = ("source_id", "source_kind", "revision", "locator", "license")
    if any(not isinstance(source.get(key), str) or not source[key].strip() for key in required):
        raise GaifiaError("manifest source provenance and license fields must be non-empty")
    if source["license"] != "CC0-1.0" or source["source_kind"] != "synthetic_generated":
        raise GaifiaError("pilot accepts only its explicitly licensed synthetic curriculum")
    rows = raw.get("episodes")
    if not isinstance(rows, list) or not rows:
        raise GaifiaError("manifest must contain at least one episode")
    episodes: list[LearningEpisode] = []
    for row in rows:
        if not isinstance(row, dict) or row.get("domain") != "arithmetic":
            raise GaifiaError("first pilot currently accepts arithmetic episodes only")
        try:
            training = tuple(ArithmeticExample(int(x["x"]), int(x["y"]), int(x["output"]))
                             for x in row["training"])
            validation = tuple(ArithmeticExample(int(x["x"]), int(x["y"]), int(x["output"]))
                               for x in row["validation"])
            provenance = Provenance(
                source_id=source["source_id"], source_kind=source["source_kind"],
                revision=source["revision"],
                locator=f'{source["locator"]}#{row["episode_id"]}',
            )
            episodes.append(LearningEpisode(
                episode_id=row["episode_id"], procedure_id=row["procedure_id"],
                training=training, validation=validation, provenance=provenance,
                max_operators=int(row.get("max_operators", 1)),
                constants=tuple(int(x) for x in row.get("constants", [-1, 0, 1, 2])),
            ))
        except (KeyError, TypeError, ValueError) as exc:
            raise GaifiaError(f"invalid episode row: {exc}") from exc
    manifest_digest = stable_digest(raw)
    return raw, tuple(episodes), manifest_digest


def _run_launch_unlocked(
    manifest_path: str | os.PathLike[str],
    state_dir: str | os.PathLike[str],
    *,
    max_episodes: int = 1,
    max_steps: int = 500_000,
    max_candidates: int = 10_000,
    max_records: int = 10_000,
    max_wall_seconds: float = 240.0,
    code_revision: str | None = None,
    run_id: str | None = None,
    run_attempt: str | None = None,
    max_memory_mb: int = 2048,
    launch_profile_sha256: str | None = None,
) -> dict[str, Any]:
    if max_episodes < 0 or min(max_steps, max_candidates, max_records) < 0 or max_wall_seconds < 0:
        raise GaifiaError("training budgets cannot be negative")
    if max_memory_mb < 256:
        raise GaifiaError("memory limit must be at least 256 MiB")
    if launch_profile_sha256 is not None and (len(launch_profile_sha256) != 64 or any(c not in "0123456789abcdef" for c in launch_profile_sha256)):
        raise GaifiaError("launch profile digest must be a lowercase SHA-256")
    cpu_started = time.process_time()
    manifest, episodes, manifest_digest = load_manifest(manifest_path)
    state = Path(state_dir)
    state.mkdir(parents=True, exist_ok=True)
    revision = code_revision or os.environ.get("GITHUB_SHA") or "local-unpinned"
    lock_path = state / "launch-lock.json"
    lock = {
        "schema": SCHEMA,
        "session_id": manifest.get("session_id", DEFAULT_SESSION_ID),
        "manifest_sha256": manifest_digest,
        "launch_profile_sha256": launch_profile_sha256,
        "code_revision": revision,
        "python_version": ".".join(platform.python_version_tuple()[:2]),
    }
    if lock_path.exists():
        try:
            existing = json.loads(lock_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise GaifiaError(f"training launch lock is corrupt: {exc}") from exc
        if existing != lock:
            raise GaifiaError("frozen launch lock mismatch; refusing unsafe checkpoint resume")
    else:
        _atomic_json(lock_path, lock)

    memory_path = state / "cognitive-memory.json"
    journal_path = state / "session-journal.json"
    store = PersistentCognitiveStore(memory_path)
    budget = ResourceBudget(
        max_steps=max_steps, max_candidates=max_candidates,
        max_records=max_records, max_wall_seconds=max_wall_seconds,
    )
    progress = run_training_session(
        store, journal_path, lock["session_id"], episodes,
        max_episodes=max_episodes, budget_per_episode=budget,
    )
    memory_raw = memory_path.read_bytes() if memory_path.exists() else b""
    journal_raw = journal_path.read_bytes() if journal_path.exists() else b""
    timestamp = datetime.now(timezone.utc).isoformat()
    peak_rss_bytes = None
    if resource is not None:
        peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_rss_bytes = int(peak_rss * (1024 if sys.platform.startswith("linux") else 1))
    result = {
        "schema": SCHEMA,
        "timestamp_utc": timestamp,
        "run_id": run_id or os.environ.get("GITHUB_RUN_ID", "local"),
        "run_attempt": run_attempt or os.environ.get("GITHUB_RUN_ATTEMPT", "1"),
        "code_revision": revision,
        "manifest_sha256": manifest_digest,
        "launch_profile_sha256": launch_profile_sha256,
        "session_id": progress.session_id,
        "total_episodes": progress.total_episodes,
        "next_episode": progress.next_episode,
        "completed": list(progress.completed),
        "learned": list(progress.learned),
        "not_learned": list(progress.not_learned),
        "deferred": list(progress.deferred),
        "invalid": list(progress.invalid),
        "paused": progress.paused,
        "complete": progress.complete,
        "cognitive_record_count": len(store.records()),
        "memory_sha256": hashlib.sha256(memory_raw).hexdigest(),
        "session_journal_sha256": hashlib.sha256(journal_raw).hexdigest(),
        "resource_metrics": {
            "process_cpu_seconds": round(time.process_time() - cpu_started, 6),
            "peak_rss_bytes": peak_rss_bytes,
            "memory_limit_mb": max_memory_mb,
        },
        "budget": {
            "max_steps": max_steps, "max_candidates": max_candidates,
            "max_records": max_records, "max_wall_seconds": max_wall_seconds,
            "steps_used": budget.steps_used, "candidates_used": budget.candidates_used,
            "records_used": budget.records_used,
        },
        "interpretation": "bounded synthetic arithmetic training pilot; not general intelligence",
    }
    output_path = state / "latest-training-report.json"
    _atomic_json(output_path, result)
    metrics_path = state / "training-metrics.jsonl"
    with metrics_path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    return result


def run_launch(
    manifest_path: str | os.PathLike[str],
    state_dir: str | os.PathLike[str],
    **kwargs: Any,
) -> dict[str, Any]:
    """Serialize local training and persist a monotonic, manifest-bound run cursor."""
    from .training_run_control import RunCheckpoint, RunControlError, TrainingProcessLock

    manifest, _, manifest_digest = load_manifest(manifest_path)
    revision = kwargs.get("code_revision") or os.environ.get("GITHUB_SHA") or "local-unpinned"
    frozen_manifest = {
        "manifest_sha256": manifest_digest,
        "launch_profile_sha256": kwargs.get("launch_profile_sha256"),
        "code_revision": revision,
        "python_version": ".".join(platform.python_version_tuple()[:2]),
        "session_id": manifest.get("session_id", DEFAULT_SESSION_ID),
    }
    state = Path(state_dir)
    state.mkdir(parents=True, exist_ok=True)
    try:
        with TrainingProcessLock(state / "training-process.lock"):
            checkpoint = RunCheckpoint(state / "run-checkpoint.json", frozen_manifest)
            # Validate recovery metadata before any learner can mutate cognitive state.
            # The G27 session journal is the authoritative per-episode commit log;
            # this outer checkpoint must never claim progress beyond that journal.
            checkpoint_state = checkpoint.load()
            journal_path = state / "session-journal.json"
            if checkpoint_state is not None:
                if not journal_path.is_file():
                    if int(checkpoint_state.get("cursor", 0)) != 0:
                        raise GaifiaError(
                            "run checkpoint has committed progress but its session journal is missing"
                        )
                else:
                    try:
                        journal_envelope = json.loads(journal_path.read_text(encoding="utf-8"))
                        journal_payload = journal_envelope.get("payload")
                        journal_digest = journal_envelope.get("digest")
                        if (not isinstance(journal_payload, dict)
                                or stable_digest(journal_payload) != journal_digest):
                            raise GaifiaError("training-session journal integrity check failed")
                        journal_cursor = journal_payload.get("next_episode")
                        if (isinstance(journal_cursor, bool)
                                or not isinstance(journal_cursor, int) or journal_cursor < 0):
                            raise GaifiaError("training-session journal cursor is invalid")
                        if int(checkpoint_state.get("cursor", 0)) > journal_cursor:
                            raise GaifiaError(
                                "run checkpoint is ahead of the committed session journal"
                            )
                    except (OSError, ValueError, TypeError, AttributeError) as exc:
                        raise GaifiaError(f"cannot validate training recovery journal: {exc}") from exc
            result = _run_launch_unlocked(manifest_path, state_dir, **kwargs)
            checkpoint.save(
                cursor=int(result["next_episode"]),
                phase="complete" if result["complete"] else "acquisition",
                status=("complete" if result["complete"] else
                        "blocked" if result["invalid"] else "paused"),
                metrics={
                    "learned": len(result["learned"]),
                    "not_learned": len(result["not_learned"]),
                    "deferred": len(result["deferred"]),
                    "invalid": len(result["invalid"]),
                },
            )
            return result
    except RunControlError as exc:
        raise GaifiaError(f"training run control blocked launch: {exc}") from exc


def _apply_memory_limit(max_memory_mb: int) -> None:
    if max_memory_mb < 256:
        raise GaifiaError("memory limit must be at least 256 MiB")
    if resource is None:
        raise GaifiaError("this training launcher requires POSIX resource limits")
    requested = max_memory_mb * 1024 * 1024
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    target = requested if hard == resource.RLIM_INFINITY else min(requested, hard)
    resource.setrlimit(resource.RLIMIT_AS, (target, target))


def load_launch_profile(path: str | os.PathLike[str]) -> tuple[dict[str, Any], str]:
    """Load a pinned, bounded launch profile; paths must stay inside the repo."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GaifiaError(f"cannot read launch profile: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("schema") != 1 or raw.get("status") != "approved":
        raise GaifiaError("launch profile schema/status is not approved")
    if not isinstance(raw.get("profile_id"), str) or not raw["profile_id"].strip():
        raise GaifiaError("launch profile ID is required")
    manifest = raw.get("manifest")
    if not isinstance(manifest, str) or not manifest.strip():
        raise GaifiaError("launch profile manifest path is required")
    manifest_path = Path(manifest)
    if manifest_path.is_absolute() or ".." in manifest_path.parts:
        raise GaifiaError("launch profile manifest must be a repository-relative path")
    budgets = raw.get("budgets")
    required = ("max_episodes", "max_steps", "max_candidates", "max_records", "max_wall_seconds", "max_memory_mb")
    if not isinstance(budgets, dict) or any(key not in budgets for key in required):
        raise GaifiaError("launch profile must define every resource budget")
    for key in required:
        value = budgets[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise GaifiaError(f"launch profile budget {key} must be non-negative numeric")
        if key != "max_wall_seconds" and not isinstance(value, int):
            raise GaifiaError(f"launch profile budget {key} must be an integer")
    if budgets["max_memory_mb"] < 256 or budgets["max_episodes"] < 1:
        raise GaifiaError("launch profile memory must be >=256 MiB and episodes >=1")
    expected = raw.get("expected_source")
    runtime = raw.get("runtime")
    if not isinstance(expected, dict) or not isinstance(runtime, dict):
        raise GaifiaError("launch profile source and runtime constraints are required")
    try:
        manifest_raw = json.loads(Path(manifest).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GaifiaError(f"launch profile manifest cannot be read: {exc}") from exc
    source = manifest_raw.get("source", {})
    if (source.get("source_kind") != expected.get("kind") or source.get("license") != expected.get("license") or source.get("revision") != expected.get("revision")):
        raise GaifiaError("launch profile source pin does not match curriculum manifest")
    if runtime.get("execution") != "cpu" or runtime.get("pretrained_weights") is not False:
        raise GaifiaError("launch profile must require CPU execution without pretrained weights")
    if runtime.get("external_llm_core") is not False or runtime.get("full_dataset_download") is not False:
        raise GaifiaError("launch profile forbids external LLM core and full-corpus downloads")
    digest = hashlib.sha256(json.dumps(raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
    return raw, digest

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default=None, help="approved JSON launch profile")
    parser.add_argument("--manifest", default="curriculum/first_training_pilot.json")
    parser.add_argument("--state-dir", default=".gaifia-training-state")
    parser.add_argument("--max-episodes", type=int, default=1)
    parser.add_argument("--max-steps", type=int, default=500_000)
    parser.add_argument("--max-candidates", type=int, default=10_000)
    parser.add_argument("--max-records", type=int, default=10_000)
    parser.add_argument("--max-wall-seconds", type=float, default=240.0)
    parser.add_argument("--max-memory-mb", type=int, default=2048)
    args = parser.parse_args()
    profile_digest = None
    try:
        if args.profile:
            profile, profile_digest = load_launch_profile(args.profile)
            args.manifest = profile["manifest"]
            for key, value in profile["budgets"].items():
                setattr(args, key, value)
        _apply_memory_limit(args.max_memory_mb)
        result = run_launch(
            args.manifest, args.state_dir, max_episodes=args.max_episodes,
            max_steps=args.max_steps, max_candidates=args.max_candidates,
            max_records=args.max_records, max_wall_seconds=args.max_wall_seconds,
            max_memory_mb=args.max_memory_mb,
            launch_profile_sha256=profile_digest,
        )
    except GaifiaError as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 2 if result["invalid"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
