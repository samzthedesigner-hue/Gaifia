"""Concrete D0-D5 workload providers and durable candidate snapshot writers.

The module wires existing G60-G65 learners/evaluators to G67 without adding
placeholder evidence. Human-reviewed datasets and the D1/D5 runtime/evaluator
callbacks remain explicit inputs; the core never substitutes an external LLM.
"""
from __future__ import annotations

from dataclasses import fields, is_dataclass
from enum import Enum
import math
from pathlib import Path
import tempfile
from typing import Any, Callable, Mapping

from .core import CognitiveRecord, GaifiaError, Provenance, stable_digest
from .g56_data_governance import SplitManifest
from .g58_foundational_acquisition import FoundationalTask
from .g60_guided_competence import GuidedCompetenceTask, run_guided_competence
from .g61_task_dialogue_evaluation import DialogueDataset
from .g62_preference_data import PreferenceDataset
from .g63_preference_learning import PreferenceRanker
from .g64_post_training import PostTrainingPolicy
from .g65_continual_learning import ContinualLearningDecision
from .g67_candidate_vault import StagedCandidateVault
from .g67_d1_d2_adapters import (
    assemble_d0_d5_runner_registry, build_d1_guided_runner,
    build_d2_preference_runner, build_d3_post_training_runner,
    build_d4_continual_runner, build_d5_qualification_runner,
)
from .g67_staged_training import StageContext
from .persistent_store import PersistentCognitiveStore


def _jsonable(value: Any) -> Any:
    """Convert typed model/evidence records to strict JSON-safe primitives."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise GaifiaError("candidate payload contains a non-finite number")
        return value
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _jsonable(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise GaifiaError("candidate payload mapping keys must be strings")
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    raise GaifiaError("candidate payload contains an unsupported value type")


class CandidateSnapshotWriter:
    """Clone the committed store, append one typed result, and quarantine it."""

    def __init__(self, live_store: PersistentCognitiveStore,
                 vault: StagedCandidateVault) -> None:
        if not isinstance(live_store, PersistentCognitiveStore):
            raise GaifiaError("candidate writer requires the authoritative persistent store")
        if not isinstance(vault, StagedCandidateVault):
            raise GaifiaError("candidate writer requires the G67 candidate vault")
        self.live_store = live_store
        self.vault = vault

    def clone_store(self, context: StageContext, path: str | Path) -> PersistentCognitiveStore:
        if not isinstance(context, StageContext):
            raise GaifiaError("candidate writer requires a typed stage context")
        if stable_digest(self.live_store.snapshot()) != context.parent_state_digest:
            raise GaifiaError("stage context is bound to a stale parent memory state")
        candidate = PersistentCognitiveStore(path)
        candidate.restore_snapshot(self.live_store.snapshot(), allow_replace=True)
        return candidate

    def persist_record(
        self,
        context: StageContext,
        record_id: str,
        kind: str,
        payload: Any,
        provenance: Provenance,
        *,
        dependencies: tuple[str, ...] = (),
    ) -> str:
        safe_payload = _jsonable(payload)
        if not isinstance(safe_payload, dict):
            raise GaifiaError("candidate record payload must be a JSON object")
        with tempfile.TemporaryDirectory(prefix="gaifia-stage-candidate-") as directory:
            candidate = self.clone_store(context, Path(directory) / "candidate.json")
            record = CognitiveRecord(
                record_id, kind, safe_payload, provenance, dependencies=dependencies,
            )
            existing = candidate.get(record_id)
            if existing is not None:
                if (existing.kind != kind or existing.payload != safe_payload
                        or existing.provenance != provenance
                        or existing.dependencies != tuple(dependencies)):
                    raise GaifiaError("candidate record ID already contains different state")
            else:
                candidate.add(record)
            return self.vault.persist_context(context, candidate.snapshot())


def build_d1_guided_stage_runner(
    *,
    live_store: PersistentCognitiveStore,
    vault: StagedCandidateVault,
    split_manifest: SplitManifest,
    guided_tasks: tuple[GuidedCompetenceTask, ...],
    dialogue_dataset: DialogueDataset,
    dialogue_runtime_factory: Callable[[PersistentCognitiveStore, StageContext], Callable],
) -> Callable[[StageContext], Any]:
    """Run real G60 guided acquisition, then G61 against that candidate state."""
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("D1 provider requires a verified G56 split")
    tasks = tuple(guided_tasks)
    if not tasks or any(not isinstance(row, GuidedCompetenceTask) for row in tasks):
        raise GaifiaError("D1 provider requires typed G60 guided tasks")
    if not isinstance(dialogue_dataset, DialogueDataset):
        raise GaifiaError("D1 provider requires a typed G61 dialogue dataset")
    if dialogue_dataset.split_manifest.digest != split_manifest.digest:
        raise GaifiaError("D1 G60 and G61 workloads must share one frozen split")
    if not callable(dialogue_runtime_factory):
        raise GaifiaError("D1 provider requires Gaifia's dialogue runtime factory")
    writer = CandidateSnapshotWriter(live_store, vault)
    state: dict[str, Any] = {}

    def guided_training(context: StageContext) -> str:
        if context.manifest.split_manifest_digest != split_manifest.digest:
            raise GaifiaError("D1 guided data differs from the frozen G67 split")
        previous = state.pop("temporary", None)
        if previous is not None:
            previous.cleanup()
        temporary = tempfile.TemporaryDirectory(prefix="gaifia-d1-guided-")
        try:
            candidate = writer.clone_store(context, Path(temporary.name) / "candidate.json")
            result = run_guided_competence(
                candidate, split_manifest, tasks, budget=context.budget,
            )
            digest = vault.persist_context(context, candidate.snapshot())
            state["temporary"] = temporary
            state["candidate"] = candidate
            state["guidance_result"] = result
            return digest
        except Exception:
            temporary.cleanup()
            raise

    def dialogue_workload(context: StageContext):
        candidate = state.get("candidate")
        if not isinstance(candidate, PersistentCognitiveStore):
            raise GaifiaError("D1 dialogue evaluation has no isolated G60 candidate")
        before_factory = stable_digest(candidate.snapshot())
        runtime = dialogue_runtime_factory(candidate, context)
        if not callable(runtime):
            raise GaifiaError("D1 runtime factory did not return a dialogue runner")
        if stable_digest(candidate.snapshot()) != before_factory:
            raise GaifiaError("D1 runtime factory mutated candidate memory before held-out evaluation")

        def guarded_runtime(scenario, turn, history):
            before_turn = stable_digest(candidate.snapshot())
            outcome = runtime(scenario, turn, history)
            if stable_digest(candidate.snapshot()) != before_turn:
                raise GaifiaError("D1 held-out dialogue evaluation mutated candidate memory")
            return outcome

        return dialogue_dataset, guarded_runtime

    base_runner = build_d1_guided_runner(
        guided_training=guided_training,
        dialogue_workload=dialogue_workload,
    )

    def run(context: StageContext):
        try:
            return base_runner(context)
        finally:
            temporary = state.pop("temporary", None)
            state.clear()
            if temporary is not None:
                temporary.cleanup()

    return run


def build_d2_preference_stage_runner(
    *,
    live_store: PersistentCognitiveStore,
    vault: StagedCandidateVault,
    dataset: PreferenceDataset,
    epochs: int = 250,
):
    if not isinstance(dataset, PreferenceDataset):
        raise GaifiaError("D2 provider requires a validated human-preference dataset")
    writer = CandidateSnapshotWriter(live_store, vault)
    pin = dataset.split_manifest.dataset_pin

    def snapshot(context: StageContext, ranker: PreferenceRanker) -> str:
        if not isinstance(ranker, PreferenceRanker):
            raise GaifiaError("D2 snapshot requires the trained PreferenceRanker")
        return writer.persist_record(
            context, "preference-ranker:" + ranker.model_id, "preference_ranker",
            ranker, Provenance(pin.dataset_id, "human_preference_ranker",
                               revision=pin.version, locator=pin.source_url),
        )

    return build_d2_preference_runner(
        preference_workload=lambda context: dataset,
        candidate_snapshot=snapshot, epochs=epochs,
    )


def build_d3_post_training_stage_runner(
    *,
    live_store: PersistentCognitiveStore,
    vault: StagedCandidateVault,
    post_training_workload: Callable[[StageContext], tuple],
):
    if not callable(post_training_workload):
        raise GaifiaError("D3 provider requires a policy and sealed scenario workload callback")
    writer = CandidateSnapshotWriter(live_store, vault)

    def snapshot(context: StageContext, policy: PostTrainingPolicy) -> str:
        if not isinstance(policy, PostTrainingPolicy):
            raise GaifiaError("D3 snapshot requires a typed PostTrainingPolicy")
        ranker = policy.ranker
        return writer.persist_record(
            context, "post-training-policy:" + policy.digest, "post_training_policy",
            policy, Provenance(ranker.model_id, "post_training_policy",
                               revision=ranker.version, locator=ranker.training_digest),
        )

    return build_d3_post_training_runner(
        post_training_workload=post_training_workload,
        candidate_snapshot=snapshot,
    )


def build_d4_continual_stage_runner(
    *,
    live_store: PersistentCognitiveStore,
    vault: StagedCandidateVault,
    continual_workload: Callable[[StageContext], tuple],
):
    if not callable(continual_workload):
        raise GaifiaError("D4 provider requires a typed new-skill/replay workload callback")
    writer = CandidateSnapshotWriter(live_store, vault)

    def snapshot(context: StageContext, decision: ContinualLearningDecision) -> str:
        if not isinstance(decision, ContinualLearningDecision):
            raise GaifiaError("D4 snapshot requires a typed continual-learning decision")
        ranker = decision.candidate_ranker
        return writer.persist_record(
            context, "continual-update:" + ranker.model_id, "continual_learning_decision",
            decision, Provenance(ranker.model_id, "continual_learning_decision",
                                 revision=ranker.version, locator=ranker.training_digest),
        )

    return build_d4_continual_runner(
        continual_workload=continual_workload, candidate_snapshot=snapshot,
    )


def build_d5_qualification_stage_runner(
    *,
    live_store: PersistentCognitiveStore,
    vault: StagedCandidateVault,
    qualification_evaluator: Callable[[StageContext], Any],
    evaluator_source_id: str,
    evaluator_revision: str,
):
    if (not callable(qualification_evaluator)
            or not isinstance(evaluator_source_id, str) or not evaluator_source_id.strip()
            or not isinstance(evaluator_revision, str) or not evaluator_revision.strip()):
        raise GaifiaError("D5 requires an identified independent sealed evaluator")
    writer = CandidateSnapshotWriter(live_store, vault)

    def snapshot(context: StageContext, evidence) -> str:
        return writer.persist_record(
            context, "qualification-evidence:" + evidence.report_digest,
            "qualification_evidence", evidence,
            Provenance(evaluator_source_id, "independent_sealed_evaluator",
                       revision=evaluator_revision, locator=evidence.report_digest),
        )

    return build_d5_qualification_runner(
        qualification_evaluator=qualification_evaluator,
        candidate_snapshot=snapshot,
    )


__all__ = [
    "CandidateSnapshotWriter", "build_d1_guided_stage_runner",
    "build_d2_preference_stage_runner", "build_d3_post_training_stage_runner",
    "build_d4_continual_stage_runner", "build_d5_qualification_stage_runner",
]
