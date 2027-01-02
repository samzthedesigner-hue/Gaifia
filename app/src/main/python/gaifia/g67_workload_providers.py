"""Concrete D0-D5 workload providers and durable candidate snapshot writers.

The module wires existing G60-G65 learners/evaluators to G67 without adding
placeholder evidence. Human-reviewed datasets and the D1/D5 runtime/evaluator
callbacks remain explicit inputs; the core never substitutes an external LLM.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
import hashlib
from enum import Enum
import math
from pathlib import Path
import tempfile
from typing import Any, Callable, Mapping

from .core import CognitiveRecord, GaifiaError, Provenance, stable_digest
from .g55_training_contract import TrainingStage
from .g56_data_governance import DatasetSourcePin, SplitManifest
from .g58_foundational_acquisition import FoundationalEvidence, FoundationalTask
from .g85_foundational_stage import (
    D0FoundationalReport, HeldOutAcquisitionChallenge, run_d0_foundational_stage,
)
from .g85_provider_adapter import (
    build_foundational_provider_parts, build_held_out_acquisition_challenge,
    build_compositional_transfer_challenge,
)
from .g85_compositional_transfer import CompositionalTransferChallenge
from .g67_d0_adapter import D0CampaignBinding, bind_d0_foundational_campaign
from .provider_curriculum import ProviderDatasetCard, ProviderReview, canonical_license
from .g60_guided_competence import GuidedCompetenceTask, run_guided_competence
from .g61_task_dialogue_evaluation import DialogueDataset
from .g62_preference_data import PreferenceDataset
from .g63_preference_learning import PreferenceRanker, train_preference_ranker
from .g64_post_training import PostTrainingPolicy
from .g65_continual_learning import ContinualLearningDecision
from .g67_candidate_vault import StagedCandidateVault
from .g67_d1_d2_adapters import (
    assemble_d0_d5_runner_registry, build_d1_guided_runner,
    build_d2_preference_runner, build_d3_post_training_runner,
    build_d4_continual_runner, build_d5_qualification_runner,
)
from .g67_staged_training import StageContext, expected_stage_split_digest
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


@dataclass(frozen=True, slots=True)
class D0FoundationalWorkload:
    """Three independently reviewed provider pins plus real typed D0 evidence."""

    source_split: SplitManifest
    tasks: tuple[FoundationalTask, ...]
    test_evidence: Mapping[str, tuple[FoundationalEvidence, ...]]
    calibration_evidence: Mapping[str, tuple[FoundationalEvidence, ...]]
    held_out: HeldOutAcquisitionChallenge
    transfer: CompositionalTransferChallenge
    source_card: ProviderDatasetCard
    source_review: ProviderReview
    held_out_card: ProviderDatasetCard
    held_out_review: ProviderReview
    transfer_card: ProviderDatasetCard
    transfer_review: ProviderReview
    source_stream_digest: str
    held_out_stream_digest: str
    transfer_stream_digest: str

    def __post_init__(self) -> None:
        for name in ("source_stream_digest", "held_out_stream_digest",
                     "transfer_stream_digest"):
            value = getattr(self, name)
            if (not isinstance(value, str) or len(value) != 64
                    or any(char not in "0123456789abcdef" for char in value)):
                raise GaifiaError(name + " must be a SHA-256 digest")


def validate_provider_review_pin(
    pin: DatasetSourcePin, card: ProviderDatasetCard, review: ProviderReview,
) -> None:
    """Bind human rights/safety/privacy/benchmark/quality review to one exact pin."""
    if not isinstance(pin, DatasetSourcePin):
        raise GaifiaError("D0 requires a pinned dataset source")
    if not isinstance(card, ProviderDatasetCard) or not isinstance(review, ProviderReview):
        raise GaifiaError("D0 requires a provider card and explicit human review")
    if (card.dataset_id != pin.dataset_id or card.revision != pin.version
            or canonical_license(card.license_id) != canonical_license(pin.license_id)):
        raise GaifiaError("D0 provider card does not match its immutable dataset pin")
    review.validate(card)


def build_reviewed_d0_workload(
    *,
    source_split: SplitManifest,
    source_rows,
    source_card: ProviderDatasetCard,
    source_review: ProviderReview,
    held_out_split: SplitManifest,
    held_out_rows,
    held_out_card: ProviderDatasetCard,
    held_out_review: ProviderReview,
    transfer_split: SplitManifest,
    transfer_rows,
    transfer_card: ProviderDatasetCard,
    transfer_review: ProviderReview,
    calibration_group_count: int = 2,
) -> D0FoundationalWorkload:
    """Assemble all three independently reviewed provider sources into D0.

    Source and held-out rows are converted into G58 acquisition tasks and G59
    test/calibration evidence. Transfer rows are converted into sealed target
    cases for the exact source procedures. No missing provider data is filled
    with synthetic examples.
    """
    for split, card, review in (
        (source_split, source_card, source_review),
        (held_out_split, held_out_card, held_out_review),
        (transfer_split, transfer_card, transfer_review),
    ):
        if not isinstance(split, SplitManifest) or not split.verify():
            raise GaifiaError("D0 workload assembly requires three verified G56 splits")
        validate_provider_review_pin(split.dataset_pin, card, review)
    pins = (source_split.dataset_pin, held_out_split.dataset_pin, transfer_split.dataset_pin)
    if len({pin.dataset_id for pin in pins}) != 3:
        raise GaifiaError("D0 requires three independent provider dataset identities")
    if transfer_split.dataset_pin.domain == source_split.dataset_pin.domain:
        raise GaifiaError("D0 transfer provider must pin a distinct target domain")
    def freeze_stream(rows, label):
        try:
            frozen = rows if isinstance(rows, tuple) else tuple(rows)
        except TypeError as exc:
            raise GaifiaError(label + " provider stream must be iterable JSONL bytes") from exc
        digest = hashlib.sha256()
        total_bytes = 0
        for row in frozen:
            if not isinstance(row, bytes):
                raise GaifiaError(label + " provider stream must contain normalized JSONL bytes")
            total_bytes += len(row)
            if total_bytes > 16 * 1024 * 1024:
                raise GaifiaError(label + " provider stream exceeds the 16 MiB D0 intake bound")
            digest.update(row)
        if not frozen:
            raise GaifiaError(label + " provider stream is empty")
        return frozen, digest.hexdigest()

    # Parse one stream at a time to avoid retaining three raw provider bundles.
    source_rows, source_stream_digest = freeze_stream(source_rows, "source")
    source_parts = build_foundational_provider_parts(
        source_split, source_rows, calibration_group_count=calibration_group_count,
    )
    del source_rows
    held_out_rows, held_out_stream_digest = freeze_stream(held_out_rows, "held-out")
    held_out = build_held_out_acquisition_challenge(
        held_out_split, held_out_rows, calibration_group_count=calibration_group_count,
    )
    del held_out_rows
    transfer_rows, transfer_stream_digest = freeze_stream(transfer_rows, "transfer")
    transfer = build_compositional_transfer_challenge(
        transfer_split, transfer_rows, source_parts.tasks,
    )
    del transfer_rows
    return D0FoundationalWorkload(
        source_split, source_parts.tasks, source_parts.test_evidence,
        source_parts.calibration_evidence, held_out, transfer,
        source_card, source_review, held_out_card, held_out_review,
        transfer_card, transfer_review, source_stream_digest,
        held_out_stream_digest, transfer_stream_digest,
    )


def d0_workload_manifest_pins(workload: D0FoundationalWorkload) -> dict[str, str]:
    """Return the exact immutable identities that must be frozen in G67's manifest."""
    if not isinstance(workload, D0FoundationalWorkload):
        raise GaifiaError("D0 manifest pins require a typed foundational workload")
    source = workload.source_split.dataset_pin
    held = workload.held_out.split_manifest.dataset_pin
    transfer = workload.transfer.split_manifest.dataset_pin
    return {
        "d0_dataset_id": source.dataset_id,
        "d0_dataset_revision": source.version,
        "d0_source_license_id": source.license_id,
        "d0_source_split_digest": workload.source_split.digest,
        "d0_source_stream_digest": workload.source_stream_digest,
        "d0_review_id": workload.source_review.review_id,
        "d0_held_out_dataset_id": held.dataset_id,
        "d0_held_out_dataset_revision": held.version,
        "d0_held_out_license_id": held.license_id,
        "d0_held_out_split_digest": workload.held_out.split_manifest.digest,
        "d0_held_out_stream_digest": workload.held_out_stream_digest,
        "d0_held_out_review_id": workload.held_out_review.review_id,
        "d0_transfer_dataset_id": transfer.dataset_id,
        "d0_transfer_dataset_revision": transfer.version,
        "d0_transfer_license_id": transfer.license_id,
        "d0_transfer_split_digest": workload.transfer.split_manifest.digest,
        "d0_transfer_stream_digest": workload.transfer_stream_digest,
        "d0_transfer_review_id": workload.transfer_review.review_id,
    }


def _validate_d0_workload(context: StageContext, workload: D0FoundationalWorkload) -> None:
    if not isinstance(workload, D0FoundationalWorkload):
        raise GaifiaError("D0 workload provider must return a typed reviewed workload")
    if (not isinstance(workload.held_out, HeldOutAcquisitionChallenge)
            or not isinstance(workload.transfer, CompositionalTransferChallenge)):
        raise GaifiaError("D0 requires typed held-out acquisition and transfer challenges")
    if not isinstance(workload.source_split, SplitManifest) or not workload.source_split.verify():
        raise GaifiaError("D0 source split must be a verified immutable manifest")
    if (not isinstance(workload.test_evidence, Mapping)
            or not isinstance(workload.calibration_evidence, Mapping)):
        raise GaifiaError("D0 sealed test and calibration evidence must be typed mappings")
    if expected_stage_split_digest(
        context.manifest, TrainingStage.FOUNDATIONAL_ACQUISITION,
    ) != workload.source_split.digest:
        raise GaifiaError("D0 source split differs from the frozen staged manifest")
    validate_provider_review_pin(
        workload.source_split.dataset_pin, workload.source_card, workload.source_review,
    )
    held_split = workload.held_out.split_manifest
    transfer_split = workload.transfer.split_manifest
    if not isinstance(held_split, SplitManifest) or not held_split.verify():
        raise GaifiaError("D0 held-out acquisition split must be independently verified")
    if not isinstance(transfer_split, SplitManifest) or not transfer_split.verify():
        raise GaifiaError("D0 compositional-transfer split must be independently verified")
    validate_provider_review_pin(held_split.dataset_pin, workload.held_out_card,
                                 workload.held_out_review)
    validate_provider_review_pin(transfer_split.dataset_pin, workload.transfer_card,
                                 workload.transfer_review)
    pins = (workload.source_split.dataset_pin, held_split.dataset_pin, transfer_split.dataset_pin)
    if len({pin.dataset_id for pin in pins}) != 3:
        raise GaifiaError("D0 source, held-out and transfer datasets must be three independent providers/pins")
    expected = d0_workload_manifest_pins(workload)
    configuration = dict(context.manifest.configuration)
    for key, value in expected.items():
        if configuration.get(key) != value:
            raise GaifiaError("G67 manifest is not frozen to the reviewed D0 pin: " + key)
    tasks = tuple(workload.tasks)
    if not tasks or any(not isinstance(task, FoundationalTask) for task in tasks):
        raise GaifiaError("D0 requires non-empty typed foundational tasks")
    if any(task.domain != workload.source_split.dataset_pin.domain for task in tasks):
        raise GaifiaError("D0 task domain differs from the reviewed source pin")
    procedure_ids = {task.procedure_id for task in tasks}
    if set(workload.test_evidence) != procedure_ids:
        raise GaifiaError("D0 sealed test evidence must match every foundational task")
    if set(workload.calibration_evidence) - procedure_ids:
        raise GaifiaError("D0 calibration evidence references an unknown foundational task")


def build_d0_foundational_stage_binding(
    *,
    live_store: PersistentCognitiveStore,
    candidate_root: str | Path,
    run_id: str,
    workload_provider: Callable[[StageContext], D0FoundationalWorkload],
) -> D0CampaignBinding:
    """Build a durable, reviewed D0 runner/commit pair for the G67 campaign."""
    if not isinstance(live_store, PersistentCognitiveStore) or not callable(workload_provider):
        raise GaifiaError("D0 stage binding requires the live store and workload provider")
    if (not isinstance(run_id, str) or not run_id
            or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in run_id)):
        raise GaifiaError("D0 stage binding requires a safe frozen run ID")
    run_directory = Path(candidate_root).expanduser().resolve() / run_id
    candidate_path = run_directory / "D0.snapshot.json"
    report_path = run_directory / "D0.report.json"
    active: dict[str, StageContext] = {}

    def execute() -> D0FoundationalReport:
        context = active.get("context")
        if context is None or context.manifest.run_id != run_id:
            raise GaifiaError("D0 workload execution is not bound to its frozen run context")
        workload = workload_provider(context)
        _validate_d0_workload(context, workload)
        return run_d0_foundational_stage(
            live_store, workload.source_split, workload.tasks, workload.test_evidence,
            calibration_evidence=workload.calibration_evidence,
            held_out_acquisition=workload.held_out,
            compositional_transfer=workload.transfer,
            budget=context.budget,
            candidate_state_path=candidate_path,
        )

    binding = bind_d0_foundational_campaign(
        execute, live_store, report_path=report_path,
        candidate_state_path=candidate_path,
    )

    def runner(context: StageContext):
        if not isinstance(context, StageContext) or context.stage is not TrainingStage.FOUNDATIONAL_ACQUISITION:
            raise GaifiaError("D0 provider runner requires the typed D0 stage context")
        if context.manifest.run_id != run_id:
            raise GaifiaError("D0 provider runner received a different staged run ID")
        active["context"] = context
        try:
            return binding.runner(context)
        finally:
            active.pop("context", None)

    return D0CampaignBinding(runner, binding.commit)


def assemble_provider_stage_registry(
    d0_binding: D0CampaignBinding, *,
    d1_runner: Callable, d2_runner: Callable, d3_runner: Callable,
    d4_runner: Callable, d5_runner: Callable,
) -> tuple[dict, Callable[[str, str], str]]:
    """Assemble all six real stage callbacks and the D0-specific commit boundary."""
    if not isinstance(d0_binding, D0CampaignBinding):
        raise GaifiaError("provider campaign requires a durable D0 campaign binding")
    runners = assemble_d0_d5_runner_registry(
        d0_runner=d0_binding.runner, d1_runner=d1_runner, d2_runner=d2_runner,
        d3_runner=d3_runner, d4_runner=d4_runner, d5_runner=d5_runner,
    )
    return runners, d0_binding.commit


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
        if expected_stage_split_digest(
            context.manifest, TrainingStage.GUIDED_COMPETENCE,
        ) != split_manifest.digest:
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


def build_d4_continual_workload_provider(
    *,
    previous_ranker: PreferenceRanker,
    new_data: PreferenceDataset,
    replay_data: PreferenceDataset,
    resource_usage: Mapping[str, float],
    resource_limits: Mapping[str, float],
    rollback_verifier: Callable[[StageContext, PreferenceRanker, PreferenceRanker], bool],
    provenance_verifier: Callable[[StageContext, PreferenceDataset, PreferenceDataset], bool],
    epochs: int = 300,
) -> Callable[[StageContext], tuple]:
    """Create D4's candidate ranker from reviewed new-skill data and replay data.

    Rollback and provenance are explicit executable checks; this helper never
    substitutes truthy constants for either qualification.
    """
    if not isinstance(previous_ranker, PreferenceRanker):
        raise GaifiaError("D4 requires a previously promoted preference ranker")
    if not isinstance(new_data, PreferenceDataset) or not isinstance(replay_data, PreferenceDataset):
        raise GaifiaError("D4 requires typed new-skill and replay preference datasets")
    if not callable(rollback_verifier) or not callable(provenance_verifier):
        raise GaifiaError("D4 requires executable rollback and provenance verifiers")
    if isinstance(epochs, bool) or not isinstance(epochs, int) or not 1 <= epochs <= 5000:
        raise GaifiaError("D4 preference training epochs must be in [1,5000]")
    if not isinstance(resource_usage, Mapping) or not isinstance(resource_limits, Mapping):
        raise GaifiaError("D4 resource usage and limits must be mappings")
    usage = dict(resource_usage)
    limits = dict(resource_limits)
    if not usage or not limits:
        raise GaifiaError("D4 resource usage and limits must be explicit")
    for values in (usage, limits):
        if any(not isinstance(key, str) or not key.strip()
               or isinstance(value, bool) or not isinstance(value, (int, float))
               or not math.isfinite(float(value)) or value < 0
               for key, value in values.items()):
            raise GaifiaError("D4 resource metrics must be finite non-negative numbers")

    def provide(context: StageContext):
        if context.stage is not TrainingStage.CONTINUAL_LEARNING:
            raise GaifiaError("D4 workload provider received a non-D4 stage")
        candidate_ranker = train_preference_ranker(
            new_data, context.prior_gate_evidence, epochs=epochs,
        )
        rollback_ok = rollback_verifier(context, previous_ranker, candidate_ranker)
        provenance_ok = provenance_verifier(context, new_data, replay_data)
        if not isinstance(rollback_ok, bool) or not isinstance(provenance_ok, bool):
            raise GaifiaError("D4 rollback/provenance verifiers must return booleans")
        return (
            previous_ranker, candidate_ranker, new_data, replay_data,
            dict(usage), dict(limits), rollback_ok, provenance_ok,
        )

    return provide


def build_d4_continual_workload_provider(
    *,
    previous_ranker: PreferenceRanker,
    new_skill_dataset: PreferenceDataset,
    replay_dataset: PreferenceDataset,
    resource_profile: Callable[[StageContext], tuple[dict[str, float], dict[str, float]]],
    rollback_verifier: Callable[[StageContext], bool],
    provenance_verifier: Callable[[StageContext], bool],
    epochs: int = 250,
) -> Callable[[StageContext], tuple]:
    """Create a real D4 workload from reviewed new-skill and replay preference data.

    The candidate ranker is trained at stage execution using the frozen D0-D3
    gate evidence. Resource, rollback and provenance checks are invoked at
    execution time rather than accepted as pre-filled booleans.
    """
    if not isinstance(previous_ranker, PreferenceRanker):
        raise GaifiaError("D4 workload requires the currently active previous ranker")
    if not isinstance(new_skill_dataset, PreferenceDataset) or not isinstance(replay_dataset, PreferenceDataset):
        raise GaifiaError("D4 workload requires typed new-skill and replay preference datasets")
    if new_skill_dataset.rubric.digest != replay_dataset.rubric.digest:
        raise GaifiaError("D4 new-skill and replay datasets must share one immutable rubric")
    if (not callable(resource_profile) or not callable(rollback_verifier)
            or not callable(provenance_verifier)):
        raise GaifiaError("D4 requires live resource, rollback and provenance verification callbacks")
    if isinstance(epochs, bool) or not isinstance(epochs, int) or epochs < 1:
        raise GaifiaError("D4 training epochs must be a positive integer")

    def workload(context: StageContext):
        if not isinstance(context, StageContext) or context.stage is not TrainingStage.CONTINUAL_LEARNING:
            raise GaifiaError("D4 workload received a non-D4 stage context")
        if new_skill_dataset.split_manifest.digest != context.manifest.split_manifest_digest:
            raise GaifiaError("D4 new-skill dataset differs from the frozen campaign split")
        profile = resource_profile(context)
        if not isinstance(profile, tuple) or len(profile) != 2:
            raise GaifiaError("D4 resource profiler must return usage and limit mappings")
        usage, limits = profile
        if not isinstance(usage, Mapping) or not isinstance(limits, Mapping):
            raise GaifiaError("D4 resource usage and limits must be mappings")
        rollback_ok = rollback_verifier(context)
        provenance_ok = provenance_verifier(context)
        if type(rollback_ok) is not bool or type(provenance_ok) is not bool:
            raise GaifiaError("D4 rollback and provenance verifiers must return booleans")
        candidate = train_preference_ranker(
            new_skill_dataset, context.prior_gate_evidence, epochs=epochs,
        )
        return (
            previous_ranker, candidate, new_skill_dataset, replay_dataset,
            dict(usage), dict(limits), rollback_ok, provenance_ok,
        )

    return workload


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
    "CandidateSnapshotWriter", "D0FoundationalWorkload",
    "assemble_provider_stage_registry", "build_d0_foundational_stage_binding",
    "build_d4_continual_workload_provider",
    "build_d1_guided_stage_runner", "build_d2_preference_stage_runner",
    "build_d3_post_training_stage_runner", "build_d4_continual_stage_runner",
    "build_d4_continual_workload_provider",
    "build_d5_qualification_stage_runner", "d0_workload_manifest_pins",
    "validate_provider_review_pin",
]
