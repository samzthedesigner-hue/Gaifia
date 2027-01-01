"""G67 adapters for concrete D1 and D2 developmental learners/evaluators.

The callbacks supply reviewed, pinned workload objects and durable candidate
snapshots. These adapters execute the actual G60/G61 and G63 evaluators; they
never manufacture evidence or bypass prior-stage gates.
"""
from __future__ import annotations

from typing import Callable

from .core import GaifiaError
from .g55_training_contract import TrainingStage
from .g61_task_dialogue_evaluation import (
    DialogueDataset, DialogueEvaluation, DialogueOutcome, DialogueScenario,
    DialogueTurn, evaluate_dialogue_dataset,
)
from .g62_preference_data import PreferenceDataset
from .g63_preference_learning import (
    PreferenceRanker, evaluate_preference_ranker, train_preference_ranker,
)
from .g67_staged_training import StageContext, StageRunResult


def build_d1_guided_runner(
    *,
    guided_training: Callable[[StageContext], str],
    dialogue_workload: Callable[[StageContext], tuple[
        DialogueDataset,
        Callable[[DialogueScenario, DialogueTurn, tuple[DialogueOutcome, ...]], DialogueOutcome],
    ]],
) -> Callable[[StageContext], StageRunResult]:
    """Run G60 guided acquisition, then G61 held-out dialogue evaluation.

    guided_training must run G60 against a candidate-isolated cognitive store,
    persist its snapshot, and return that snapshot's SHA-256 digest.
    """
    if not callable(guided_training) or not callable(dialogue_workload):
        raise GaifiaError("D1 requires real guided-training and dialogue workload callbacks")

    def run(context: StageContext) -> StageRunResult:
        if context.stage is not TrainingStage.GUIDED_COMPETENCE:
            raise GaifiaError("D1 runner received a non-D1 context")
        d0 = context.prior_gate_evidence.get("D0_FOUNDATION")
        if d0 is None:
            raise GaifiaError("D1 cannot run without committed D0 evidence")
        candidate_digest = guided_training(context)
        if not isinstance(candidate_digest, str) or len(candidate_digest) != 64:
            raise GaifiaError("G60 snapshot callback must return a SHA-256 digest")
        dataset, runtime = dialogue_workload(context)
        if not isinstance(dataset, DialogueDataset) or not callable(runtime):
            raise GaifiaError("D1 workload must provide a typed DialogueDataset and runtime")
        if dataset.split_manifest.digest != context.manifest.split_manifest_digest:
            raise GaifiaError("D1 dialogue split differs from frozen G67 manifest")
        evaluation = evaluate_dialogue_dataset(dataset, runtime, split="validation")
        if not isinstance(evaluation, DialogueEvaluation):
            raise GaifiaError("G61 returned an invalid evaluation")
        return StageRunResult(candidate_digest, evaluation.gate_evidence)

    return run


def build_d2_preference_runner(
    *,
    preference_workload: Callable[[StageContext], PreferenceDataset],
    candidate_snapshot: Callable[[StageContext, PreferenceRanker], str],
    epochs: int = 250,
) -> Callable[[StageContext], StageRunResult]:
    """Run G63 human-preference learning and its held-out ranker evaluation."""
    if not callable(preference_workload) or not callable(candidate_snapshot):
        raise GaifiaError("D2 requires a real preference dataset and snapshot callback")

    def run(context: StageContext) -> StageRunResult:
        if context.stage is not TrainingStage.PREFERENCE_JUDGEMENT:
            raise GaifiaError("D2 runner received a non-D2 context")
        dataset = preference_workload(context)
        if not isinstance(dataset, PreferenceDataset):
            raise GaifiaError("D2 workload must return a validated PreferenceDataset")
        if dataset.split_manifest.digest != context.manifest.split_manifest_digest:
            raise GaifiaError("D2 preference split differs from frozen G67 manifest")
        ranker = train_preference_ranker(
            dataset, context.prior_gate_evidence, epochs=epochs,
        )
        evaluation = evaluate_preference_ranker(ranker, dataset)
        digest = candidate_snapshot(context, ranker)
        if not isinstance(digest, str) or len(digest) != 64:
            raise GaifiaError("D2 candidate snapshot callback must return a SHA-256 digest")
        return StageRunResult(digest, evaluation.gate_evidence)

    return run


__all__ = ["build_d1_guided_runner", "build_d2_preference_runner"]
