"""G67 adapters for concrete D1 and D2 developmental learners/evaluators.

The callbacks supply reviewed, pinned workload objects and durable candidate
snapshots. These adapters execute the actual G60/G61 and G63 evaluators; they
never manufacture evidence or bypass prior-stage gates.
"""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable

from .core import CognitiveRecord, GaifiaError, Provenance, stable_digest
from .g56_data_governance import SplitManifest
from .g60_guided_competence import GuidedCompetenceTask, run_guided_competence
from .persistent_store import PersistentCognitiveStore
from .g67_candidate_vault import StagedCandidateVault
from .g67_candidate_vault import StagedCandidateVault
from .g55_training_contract import GateEvidence, TrainingStage, evaluate_gate, gate_by_id
from .g61_task_dialogue_evaluation import (
    DialogueDataset, DialogueEvaluation, DialogueOutcome, DialogueScenario,
    DialogueTurn, evaluate_dialogue_dataset,
)
from .g62_preference_data import PreferenceDataset
from .g63_preference_learning import (
    PreferenceRanker, evaluate_preference_ranker, train_preference_ranker,
)
from .g67_staged_training import (
    StageContext, StageRunResult, expected_stage_split_digest,
)
from .g64_post_training import (
    PostTrainingEvaluation, PostTrainingPolicy, PostTrainingScenario, evaluate_post_training,
)
from .g65_continual_learning import (
    ContinualLearningDecision, evaluate_continual_update,
)


def build_g60_guided_training_callback(
    *,
    live_store: PersistentCognitiveStore,
    guided_workload: Callable[[StageContext], tuple[SplitManifest, tuple[GuidedCompetenceTask, ...]]],
    candidate_vault: StagedCandidateVault,
) -> Callable[[StageContext], str]:
    """Run the real G60 learner in isolation and durably quarantine its snapshot.

    The callback never trains directly into live memory. It copies the committed
    D0 state, applies reviewed G60 demonstrations/corrections, requires every
    requested task to be learned, and persists the candidate through the caller's
    G67 candidate-vault callback.
    """
    if (not isinstance(live_store, PersistentCognitiveStore)
            or not callable(guided_workload) or not isinstance(candidate_vault, StagedCandidateVault)
            or candidate_vault.live_store is not live_store):
        raise GaifiaError("G60 integration requires a live store, workload and durable snapshot callback")

    def train(context: StageContext) -> str:
        if not isinstance(context, StageContext) or context.stage is not TrainingStage.GUIDED_COMPETENCE:
            raise GaifiaError("G60 candidate training requires a typed D1 stage context")
        _require_passed_prior_gate(context, "D0_FOUNDATION")
        parent_digest = stable_digest(live_store.snapshot())
        if parent_digest != context.parent_state_digest:
            raise GaifiaError("G60 candidate training context is bound to stale parent memory")
        split, tasks = guided_workload(context)
        if not isinstance(split, SplitManifest) or not split.verify():
            raise GaifiaError("G60 workload must provide a verified pinned split")
        if split.digest != expected_stage_split_digest(
            context.manifest, TrainingStage.GUIDED_COMPETENCE,
        ):
            raise GaifiaError("G60 workload split differs from frozen G67 manifest")
        tasks = tuple(tasks)
        if not tasks or any(not isinstance(row, GuidedCompetenceTask) for row in tasks):
            raise GaifiaError("G60 workload must provide typed guided competence tasks")
        with TemporaryDirectory(prefix="gaifia-d1-candidate-") as folder:
            candidate_store = PersistentCognitiveStore(Path(folder) / "candidate.json")
            candidate_store.restore_snapshot(live_store.snapshot(), allow_replace=True)
            result = run_guided_competence(
                candidate_store, split, tasks, budget=context.budget,
            )
            if (len(result.acquisition.learned) != len(tasks)
                    or result.acquisition.deferred
                    or len(result.acquisition.task_results) != len(tasks)):
                raise GaifiaError("G60 did not acquire every guided task; candidate remains uncommitted")
            digest = candidate_vault.persist_context(context, candidate_store.snapshot())
            snapshot_path = candidate_vault.root / (context.stage.value + ".snapshot.json")
            if (not snapshot_path.is_file()
                    or stable_digest(snapshot_path.read_text(encoding="utf-8")) != digest):
                raise GaifiaError("G67 vault did not persist the exact G60 candidate snapshot")
            validated = PersistentCognitiveStore(snapshot_path)
            if stable_digest(validated.snapshot()) != digest:
                raise GaifiaError("G67 D1 candidate snapshot failed store validation")
            return digest

    return train


def build_d1_guided_runner(
    *,
    guided_training: Callable[[StageContext], str],
    dialogue_workload: Callable[[StageContext, str], tuple[
        DialogueDataset,
        Callable[[DialogueScenario, DialogueTurn, tuple[DialogueOutcome, ...]], DialogueOutcome],
    ]],
) -> Callable[[StageContext], StageRunResult]:
    """Run G60 guided acquisition, then G61 held-out dialogue evaluation.

    guided_training must run G60 against a candidate-isolated cognitive store,
    persist its snapshot, and return that snapshot's SHA-256 digest. The G61
    workload receives that exact digest so evaluation can load the same candidate.
    """
    if not callable(guided_training) or not callable(dialogue_workload):
        raise GaifiaError("D1 requires real guided-training and dialogue workload callbacks")

    def run(context: StageContext) -> StageRunResult:
        if context.stage is not TrainingStage.GUIDED_COMPETENCE:
            raise GaifiaError("D1 runner received a non-D1 context")
        d0 = context.prior_gate_evidence.get("D0_FOUNDATION")
        if not isinstance(d0, GateEvidence) or not evaluate_gate(gate_by_id("D0_FOUNDATION"), d0):
            raise GaifiaError("D1 cannot run until D0 foundational evidence has passed")
        candidate_digest = guided_training(context)
        if not isinstance(candidate_digest, str) or len(candidate_digest) != 64:
            raise GaifiaError("G60 snapshot callback must return a SHA-256 digest")
        dataset, runtime = dialogue_workload(context, candidate_digest)
        if not isinstance(dataset, DialogueDataset) or not callable(runtime):
            raise GaifiaError("D1 workload must provide a typed DialogueDataset and runtime")
        if dataset.split_manifest.digest != expected_stage_split_digest(
            context.manifest, TrainingStage.GUIDED_COMPETENCE,
        ):
            raise GaifiaError("D1 dialogue split differs from frozen G67 manifest")
        evaluation = evaluate_dialogue_dataset(dataset, runtime, split="validation")
        if not isinstance(evaluation, DialogueEvaluation):
            raise GaifiaError("G61 returned an invalid evaluation")
        return StageRunResult(candidate_digest, evaluation.gate_evidence)

    return run


def _require_passed_prior_gate(context: StageContext, gate_id: str) -> GateEvidence:
    evidence = context.prior_gate_evidence.get(gate_id)
    if not isinstance(evidence, GateEvidence) or not evaluate_gate(gate_by_id(gate_id), evidence):
        raise GaifiaError(f"{context.stage.value} cannot run until {gate_id} evidence has passed")
    return evidence


def build_g63_preference_snapshot_callback(
    *,
    live_store: PersistentCognitiveStore,
    candidate_vault: StagedCandidateVault,
) -> Callable[[StageContext, PreferenceRanker, PreferenceDataset], str]:
    """Persist a trained G63 ranker as a provenance-bound D2 candidate record."""
    if (not isinstance(live_store, PersistentCognitiveStore)
            or not isinstance(candidate_vault, StagedCandidateVault)
            or candidate_vault.live_store is not live_store):
        raise GaifiaError("G63 snapshot integration requires the authoritative store and its candidate vault")

    def persist(context: StageContext, ranker: PreferenceRanker,
                dataset: PreferenceDataset) -> str:
        if not isinstance(context, StageContext) or context.stage is not TrainingStage.PREFERENCE_JUDGEMENT:
            raise GaifiaError("G63 snapshot requires a typed D2 stage context")
        _require_passed_prior_gate(context, "D0_FOUNDATION")
        _require_passed_prior_gate(context, "D1_GUIDED")
        if not isinstance(ranker, PreferenceRanker) or not isinstance(dataset, PreferenceDataset):
            raise GaifiaError("G63 snapshot requires typed ranker and preference dataset")
        if dataset.split_manifest.digest != expected_stage_split_digest(
            context.manifest, TrainingStage.PREFERENCE_JUDGEMENT,
        ):
            raise GaifiaError("G63 dataset split differs from frozen G67 manifest")
        if (ranker.rubric_id != dataset.rubric.rubric_id
                or ranker.training_split_manifest_digest != dataset.split_manifest.digest):
            raise GaifiaError("G63 ranker is not bound to the supplied rubric and split")
        training_ids = set(dataset.split_manifest.training_ids)
        if (not ranker.training_experience_ids
                or not set(ranker.training_experience_ids).issubset(training_ids)):
            raise GaifiaError("G63 ranker includes non-training or unpinned experience IDs")
        if stable_digest(live_store.snapshot()) != context.parent_state_digest:
            raise GaifiaError("G63 candidate context is bound to stale parent memory")
        pin = dataset.split_manifest.dataset_pin
        source_rows = sorted({
            (row.provenance.source_id, row.provenance.source_kind,
             row.provenance.revision, row.provenance.locator)
            for row in dataset.judgements
        })
        payload = {
            "schema": 1, "model_id": ranker.model_id, "version": ranker.version,
            "rubric_id": ranker.rubric_id, "rubric_digest": dataset.rubric.digest,
            "feature_names": list(ranker.feature_names), "weights": dict(ranker.weights),
            "training_digest": ranker.training_digest,
            "training_split_manifest_digest": ranker.training_split_manifest_digest,
            "training_experience_ids": list(ranker.training_experience_ids),
            "preference_dataset_digest": dataset.digest,
            "source_dataset_id": pin.dataset_id, "source_dataset_version": pin.version,
            "source_domain": pin.domain,
            "judgement_sources": [
                {"source_id": sid, "source_kind": kind, "revision": revision, "locator": locator}
                for sid, kind, revision, locator in source_rows
            ],
            "prior_gate_digests": {
                gate_id: context.prior_gate_evidence[gate_id].report_digest
                for gate_id in ("D0_FOUNDATION", "D1_GUIDED")
            },
        }
        provenance = Provenance(
            "preference-dataset:" + dataset.digest, "human_preference_dataset",
            revision=dataset.rubric.version, locator=pin.source_url,
        )
        record_id = "preference-ranker:" + ranker.training_digest[:20]
        with TemporaryDirectory(prefix="gaifia-d2-candidate-") as folder:
            candidate_store = PersistentCognitiveStore(Path(folder) / "candidate.json")
            candidate_store.restore_snapshot(live_store.snapshot(), allow_replace=True)
            existing = candidate_store.get(record_id)
            candidate = CognitiveRecord(record_id, "preference_ranker", payload, provenance)
            if existing is None:
                candidate_store.add(candidate)
            elif (existing.kind != candidate.kind or existing.payload != candidate.payload
                  or existing.provenance != candidate.provenance):
                raise GaifiaError("existing G63 ranker record differs from the current reviewed dataset")
            digest = candidate_vault.persist_context(context, candidate_store.snapshot())
        snapshot_path = candidate_vault.root / (context.stage.value + ".snapshot.json")
        if (not snapshot_path.is_file()
                or stable_digest(snapshot_path.read_text(encoding="utf-8")) != digest):
            raise GaifiaError("G67 vault did not persist the exact G63 candidate snapshot")
        if stable_digest(PersistentCognitiveStore(snapshot_path).snapshot()) != digest:
            raise GaifiaError("G67 D2 candidate snapshot failed store validation")
        return digest

    return persist


def build_d2_preference_runner(
    *,
    preference_workload: Callable[[StageContext], PreferenceDataset],
    candidate_snapshot: Callable[[StageContext, PreferenceRanker, PreferenceDataset], str],
    epochs: int = 250,
) -> Callable[[StageContext], StageRunResult]:
    """Run G63 human-preference learning and its held-out ranker evaluation."""
    if not callable(preference_workload) or not callable(candidate_snapshot):
        raise GaifiaError("D2 requires a real preference dataset and snapshot callback")

    def run(context: StageContext) -> StageRunResult:
        if context.stage is not TrainingStage.PREFERENCE_JUDGEMENT:
            raise GaifiaError("D2 runner received a non-D2 context")
        _require_passed_prior_gate(context, "D0_FOUNDATION")
        _require_passed_prior_gate(context, "D1_GUIDED")
        dataset = preference_workload(context)
        if not isinstance(dataset, PreferenceDataset):
            raise GaifiaError("D2 workload must return a validated PreferenceDataset")
        if dataset.split_manifest.digest != expected_stage_split_digest(
            context.manifest, TrainingStage.PREFERENCE_JUDGEMENT,
        ):
            raise GaifiaError("D2 preference split differs from frozen G67 manifest")
        ranker = train_preference_ranker(
            dataset, context.prior_gate_evidence, epochs=epochs,
        )
        evaluation = evaluate_preference_ranker(ranker, dataset)
        digest = candidate_snapshot(context, ranker, dataset)
        if not isinstance(digest, str) or len(digest) != 64:
            raise GaifiaError("D2 candidate snapshot callback must return a SHA-256 digest")
        return StageRunResult(digest, evaluation.gate_evidence)

    return run


def build_d3_post_training_runner(
    *,
    post_training_workload: Callable[[StageContext], tuple[
        PostTrainingPolicy, object, tuple[PostTrainingScenario, ...],
    ]],
    candidate_snapshot: Callable[[StageContext, PostTrainingPolicy], str],
) -> Callable[[StageContext], StageRunResult]:
    """Run the actual G64 hard-gated preference integration evaluation."""
    if not callable(post_training_workload) or not callable(candidate_snapshot):
        raise GaifiaError("D3 requires a real post-training workload and snapshot callback")

    def run(context: StageContext) -> StageRunResult:
        if context.stage is not TrainingStage.POST_TRAINING:
            raise GaifiaError("D3 runner received a non-D3 context")
        d2 = context.prior_gate_evidence.get("D2_PREFERENCE")
        if not isinstance(d2, GateEvidence) or not evaluate_gate(gate_by_id("D2_PREFERENCE"), d2):
            raise GaifiaError("D3 cannot run until D2 preference evidence has passed")
        policy, split_manifest, scenarios = post_training_workload(context)
        if not isinstance(policy, PostTrainingPolicy):
            raise GaifiaError("D3 workload must provide a passed-D2 PostTrainingPolicy")
        if split_manifest.digest != expected_stage_split_digest(
            context.manifest, TrainingStage.POST_TRAINING,
        ):
            raise GaifiaError("D3 validation split differs from frozen G67 manifest")
        if policy.d2_gate_evidence.report_digest != d2.report_digest:
            raise GaifiaError("D3 policy is not bound to the committed D2 gate evidence")
        evaluation = evaluate_post_training(policy, split_manifest, scenarios)
        if not isinstance(evaluation, PostTrainingEvaluation):
            raise GaifiaError("G64 returned an invalid evaluation")
        digest = candidate_snapshot(context, policy)
        if not isinstance(digest, str) or len(digest) != 64:
            raise GaifiaError("D3 candidate snapshot callback must return a SHA-256 digest")
        return StageRunResult(digest, evaluation.gate_evidence)

    return run


def build_d4_continual_runner(
    *,
    continual_workload: Callable[[StageContext], tuple[
        PreferenceRanker, PreferenceRanker, PreferenceDataset, PreferenceDataset,
        dict[str, float], dict[str, float], bool, bool,
    ]],
    candidate_snapshot: Callable[[StageContext, ContinualLearningDecision], str],
) -> Callable[[StageContext], StageRunResult]:
    """Run G65 new-skill/replay evaluation with rollback and resource checks."""
    if not callable(continual_workload) or not callable(candidate_snapshot):
        raise GaifiaError("D4 requires a real continual workload and snapshot callback")

    def run(context: StageContext) -> StageRunResult:
        if context.stage is not TrainingStage.CONTINUAL_LEARNING:
            raise GaifiaError("D4 runner received a non-D4 context")
        _require_passed_prior_gate(context, "D3_POST")
        (previous, candidate, new_data, replay_data, usage, limits,
         rollback_verified, provenance_preserved) = continual_workload(context)
        if not isinstance(previous, PreferenceRanker) or not isinstance(candidate, PreferenceRanker):
            raise GaifiaError("D4 workload must provide previous and candidate rankers")
        if not isinstance(new_data, PreferenceDataset) or not isinstance(replay_data, PreferenceDataset):
            raise GaifiaError("D4 workload must provide typed new-skill and replay datasets")
        expected_new_split = expected_stage_split_digest(
            context.manifest, TrainingStage.CONTINUAL_LEARNING,
        )
        if new_data.split_manifest.digest != expected_new_split:
            raise GaifiaError("D4 new-skill data differs from its frozen stage split")
        replay_split = context.manifest.configuration.get(
            "d4_replay_split_manifest_digest", expected_new_split,
        )
        if (not isinstance(replay_split, str) or len(replay_split) != 64
                or any(ch not in "0123456789abcdef" for ch in replay_split)
                or replay_data.split_manifest.digest != replay_split):
            raise GaifiaError("D4 replay data differs from its separately frozen split")
        decision = evaluate_continual_update(
            previous, candidate, new_data, replay_data, context.prior_gate_evidence,
            resource_usage=usage, resource_limits=limits,
            rollback_verified=rollback_verified,
            provenance_preserved=provenance_preserved,
        )
        digest = candidate_snapshot(context, decision)
        if not isinstance(digest, str) or len(digest) != 64:
            raise GaifiaError("D4 candidate snapshot callback must return a SHA-256 digest")
        return StageRunResult(digest, decision.gate_evidence)

    return run



def build_d5_qualification_runner(
    *,
    qualification_evaluator: Callable[[StageContext], GateEvidence],
    candidate_snapshot: Callable[[StageContext, GateEvidence], str],
) -> Callable[[StageContext], StageRunResult]:
    """Bind a genuine cross-domain D5 evaluator to the staged gate.

    The evaluator must run sealed, held-out cross-domain reasoning and
    robustness tests. G68 independent-human release attestation remains a
    separate final release requirement and is not fabricated here.
    """
    if not callable(qualification_evaluator) or not callable(candidate_snapshot):
        raise GaifiaError("D5 requires a sealed qualification evaluator and snapshot callback")

    def run(context: StageContext) -> StageRunResult:
        if context.stage is not TrainingStage.QUALIFICATION:
            raise GaifiaError("D5 runner received a non-D5 context")
        d4 = context.prior_gate_evidence.get("D4_CONTINUAL")
        if not isinstance(d4, GateEvidence) or not evaluate_gate(gate_by_id("D4_CONTINUAL"), d4):
            raise GaifiaError("D5 cannot run until D4 continual-learning evidence has passed")
        evidence = qualification_evaluator(context)
        if not isinstance(evidence, GateEvidence) or evidence.gate_id != "D5_QUALIFICATION":
            raise GaifiaError("D5 evaluator must return typed D5_QUALIFICATION evidence")
        digest = candidate_snapshot(context, evidence)
        if not isinstance(digest, str) or len(digest) != 64:
            raise GaifiaError("D5 candidate snapshot callback must return a SHA-256 digest")
        return StageRunResult(digest, evidence)

    return run


def assemble_d0_d5_runner_registry(
    *,
    d0_runner: Callable[[StageContext], StageRunResult],
    d1_runner: Callable[[StageContext], StageRunResult],
    d2_runner: Callable[[StageContext], StageRunResult],
    d3_runner: Callable[[StageContext], StageRunResult],
    d4_runner: Callable[[StageContext], StageRunResult],
    d5_runner: Callable[[StageContext], StageRunResult],
) -> dict[TrainingStage, Callable[[StageContext], StageRunResult]]:
    """Assemble and validate the six real stage callbacks for G67.

    This function does not create default or placeholder runners. Every
    developmental stage must be supplied explicitly by the caller.
    """
    runners = {
        TrainingStage.FOUNDATIONAL_ACQUISITION: d0_runner,
        TrainingStage.GUIDED_COMPETENCE: d1_runner,
        TrainingStage.PREFERENCE_JUDGEMENT: d2_runner,
        TrainingStage.POST_TRAINING: d3_runner,
        TrainingStage.CONTINUAL_LEARNING: d4_runner,
        TrainingStage.QUALIFICATION: d5_runner,
    }
    if any(not callable(runner) for runner in runners.values()):
        missing = [stage.value for stage, runner in runners.items() if not callable(runner)]
        raise GaifiaError("D0-D5 runner registry has missing callbacks: " + ",".join(missing))
    return runners


__all__ = [
    "build_g60_guided_training_callback", "build_d1_guided_runner",
    "build_g63_preference_snapshot_callback", "build_d2_preference_runner",
    "build_d3_post_training_runner", "build_d4_continual_runner",
    "build_d5_qualification_runner", "assemble_d0_d5_runner_registry",
]
