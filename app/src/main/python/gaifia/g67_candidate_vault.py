"""G67 durable candidate quarantine and atomic staged promotion.

Every D0-D5 learner writes an isolated, digest-checked cognitive snapshot.
The coordinator may commit it only after its typed stage gate has passed.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Callable

from .core import GaifiaError, stable_digest
from .g55_training_contract import TrainingStage
from .g67_staged_training import (
    StageContext, StagedTrainingManifest, StagedTrainingOrchestrator,
    StagedTrainingReport, StageRunResult,
)
from .persistent_store import PersistentCognitiveStore


class StagedCandidateVault:
    """Durable per-run/per-stage candidate snapshots with parent-state CAS."""

    def __init__(self, root: str | os.PathLike[str], run_id: str,
                 live_store: PersistentCognitiveStore) -> None:
        if not isinstance(run_id, str) or not run_id.strip():
            raise GaifiaError("candidate vault requires a run ID")
        if any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in run_id):
            raise GaifiaError("candidate vault run ID contains unsafe path characters")
        if not isinstance(live_store, PersistentCognitiveStore):
            raise GaifiaError("candidate vault requires the authoritative persistent store")
        self.root = Path(root).resolve() / run_id
        self.root.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.live_store = live_store

    @staticmethod
    def _stage(stage: TrainingStage) -> str:
        if not isinstance(stage, TrainingStage):
            raise GaifiaError("candidate vault requires a typed training stage")
        return stage.value

    def persist(self, stage: TrainingStage, snapshot: str, *,
                expected_parent_digest: str) -> str:
        stage_id = self._stage(stage)
        if not isinstance(snapshot, str) or not snapshot:
            raise GaifiaError("candidate snapshot must be non-empty JSON text")
        if (not isinstance(expected_parent_digest, str) or len(expected_parent_digest) != 64
                or any(ch not in "0123456789abcdef" for ch in expected_parent_digest)):
            raise GaifiaError("candidate parent digest must be lowercase SHA-256")
        if stable_digest(self.live_store.snapshot()) != expected_parent_digest:
            raise GaifiaError("candidate parent is stale before quarantine")
        candidate_path = self.root / (stage_id + ".snapshot.json")
        metadata_path = self.root / (stage_id + ".metadata.json")
        candidate_digest = stable_digest(snapshot)
        if candidate_path.exists() or metadata_path.exists():
            if not candidate_path.exists() or not metadata_path.exists():
                raise GaifiaError("incomplete durable candidate exists; refusing overwrite")
            try:
                existing_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                existing_snapshot = candidate_path.read_text(encoding="utf-8")
            except (OSError, ValueError) as exc:
                raise GaifiaError("existing durable candidate is corrupt; refusing overwrite") from exc
            if (existing_metadata.get("run_id") == self.run_id
                    and existing_metadata.get("stage") == stage_id
                    and existing_metadata.get("parent_digest") == expected_parent_digest
                    and existing_metadata.get("candidate_digest") == candidate_digest
                    and stable_digest(existing_snapshot) == candidate_digest):
                validated = PersistentCognitiveStore(candidate_path)
                if stable_digest(validated.snapshot()) != candidate_digest:
                    raise GaifiaError("existing candidate is not a canonical cognitive-store snapshot")
                return candidate_digest
            raise GaifiaError("candidate already exists with different state; use a new run ID")
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.root,
            prefix="." + stage_id + ".", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(snapshot)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, candidate_path)
        except FileExistsError as exc:
            raise GaifiaError("candidate snapshot path already exists") from exc
        finally:
            temporary.unlink(missing_ok=True)
        try:
            validated = PersistentCognitiveStore(candidate_path)
            if stable_digest(validated.snapshot()) != candidate_digest:
                raise GaifiaError("candidate snapshot failed canonical store validation")
            metadata = {
                "schema": 1, "run_id": self.run_id, "stage": stage_id,
                "parent_digest": expected_parent_digest,
                "candidate_digest": candidate_digest,
            }
            raw = json.dumps(metadata, sort_keys=True, separators=(",", ":"), allow_nan=False)
            with metadata_path.open("x", encoding="utf-8") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            candidate_path.unlink(missing_ok=True)
            metadata_path.unlink(missing_ok=True)
            raise
        return candidate_digest

    def persist_context(self, context: StageContext, snapshot: str) -> str:
        if not isinstance(context, StageContext):
            raise GaifiaError("candidate persistence requires a typed stage context")
        if context.manifest.run_id != self.run_id:
            raise GaifiaError("stage context belongs to a different candidate-vault run")
        return self.persist(
            context.stage, snapshot,
            expected_parent_digest=context.parent_state_digest,
        )

    def commit(self, stage: TrainingStage, candidate_digest: str, *,
               expected_parent_digest: str) -> str:
        stage_id = self._stage(stage)
        candidate_path = self.root / (stage_id + ".snapshot.json")
        metadata_path = self.root / (stage_id + ".metadata.json")
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            for other in self.root.glob("*.metadata.json"):
                try:
                    other_metadata = json.loads(other.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if other_metadata.get("candidate_digest") == candidate_digest:
                    raise GaifiaError("candidate metadata is bound to a different stage")
            raise GaifiaError("durable stage candidate is missing or corrupt") from exc
        try:
            snapshot = candidate_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise GaifiaError("durable stage candidate is missing or corrupt") from exc
        if (metadata.get("schema") != 1 or metadata.get("run_id") != self.run_id
                or metadata.get("stage") != stage_id
                or metadata.get("parent_digest") != expected_parent_digest
                or metadata.get("candidate_digest") != candidate_digest):
            raise GaifiaError("candidate metadata does not match the staged commit request")
        if stable_digest(snapshot) != candidate_digest:
            raise GaifiaError("candidate snapshot digest mismatch")
        validated = PersistentCognitiveStore(candidate_path)
        if stable_digest(validated.snapshot()) != candidate_digest:
            raise GaifiaError("candidate snapshot failed persistent-store validation")
        current_digest = stable_digest(self.live_store.snapshot())
        if current_digest == candidate_digest:
            # Recovery after a crash between store promotion and journal commit.
            return candidate_digest
        self.live_store.compare_and_swap_snapshot(
            snapshot, expected_current_digest=expected_parent_digest,
        )
        committed = stable_digest(self.live_store.snapshot())
        if committed != candidate_digest:
            raise GaifiaError("staged candidate promotion changed the candidate digest")
        return committed


def candidate_snapshot_callback(vault: StagedCandidateVault):
    """Build a snapshot callback for stages that produce a candidate store."""
    if not isinstance(vault, StagedCandidateVault):
        raise GaifiaError("candidate snapshot callback requires a StagedCandidateVault")

    def persist(context: StageContext, candidate_store: PersistentCognitiveStore) -> str:
        if not isinstance(candidate_store, PersistentCognitiveStore):
            raise GaifiaError("stage candidate must be a persistent cognitive store")
        return vault.persist_context(context, candidate_store.snapshot())

    return persist


def run_staged_campaign(
    orchestrator: StagedTrainingOrchestrator,
    manifest: StagedTrainingManifest,
    stage_runners,
    vault: StagedCandidateVault,
    *,
    d0_commit: Callable[[str, str], str] | None = None,
    max_stages: int = 6,
    resume: bool = False,
) -> StagedTrainingReport:
    """Run G67 with the durable vault as its only candidate-commit boundary."""
    if not isinstance(orchestrator, StagedTrainingOrchestrator):
        raise GaifiaError("staged campaign requires a G67 orchestrator")
    if not isinstance(manifest, StagedTrainingManifest):
        raise GaifiaError("staged campaign requires a frozen manifest")
    if not isinstance(vault, StagedCandidateVault) or vault.run_id != manifest.run_id:
        raise GaifiaError("staged campaign and candidate vault run IDs must match")

    def commit(stage, candidate_digest, parent_digest):
        if stage is TrainingStage.FOUNDATIONAL_ACQUISITION:
            if not callable(d0_commit):
                raise GaifiaError(
                    "D0 promotion must use commit_d0_candidate_snapshot with its typed G85 report"
                )
            return d0_commit(candidate_digest, parent_digest)
        return vault.commit(
            stage, candidate_digest, expected_parent_digest=parent_digest,
        )

    return orchestrator.run(
        manifest, stage_runners, commit,
        max_stages=max_stages, resume=resume,
    )


__all__ = [
    "StagedCandidateVault", "candidate_snapshot_callback", "run_staged_campaign",
]
