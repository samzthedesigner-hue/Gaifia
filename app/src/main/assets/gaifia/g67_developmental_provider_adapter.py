"""Provider-backed G60/G61 workload construction with frozen split provenance."""
from __future__ import annotations

import json
from typing import Iterable

from .core import Atom, GaifiaError, Provenance, Term, TermKind
from .g56_data_governance import SplitManifest
from .g58_foundational_acquisition import FoundationalEvidence, FoundationalTask
from .g60_guided_competence import (
    GuidedCompetenceTask, GuidedCorrection, GuidedDemonstration,
)
from .g61_task_dialogue_evaluation import (
    DialogueDataset, DialogueScenario, DialogueTurn,
)
from .provider_curriculum import ProviderDatasetCard, ProviderReview, canonical_license


def _validate_pin(split: SplitManifest, card: ProviderDatasetCard, review: ProviderReview) -> None:
    if not isinstance(split, SplitManifest) or not split.verify():
        raise GaifiaError("developmental provider requires a verified G56 split")
    if not isinstance(card, ProviderDatasetCard) or not isinstance(review, ProviderReview):
        raise GaifiaError("developmental provider requires a provider card and human review")
    pin = split.dataset_pin
    if (card.dataset_id != pin.dataset_id or card.revision != pin.version
            or canonical_license(card.license_id) != canonical_license(pin.license_id)):
        raise GaifiaError("provider card differs from the frozen dataset pin")
    review.validate(card)


def _decode(line: bytes) -> tuple[dict, dict]:
    try:
        outer = json.loads(line.decode("utf-8"))
        payload = json.loads(outer["content"])
    except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        raise GaifiaError("developmental provider row is not normalized JSONL") from exc
    if not isinstance(outer, dict) or not isinstance(payload, dict):
        raise GaifiaError("developmental provider row must contain objects")
    for key in ("experience_id", "group_id", "source_locator"):
        if not isinstance(outer.get(key), str) or not outer[key].strip():
            raise GaifiaError("developmental provider row is missing " + key)
    return outer, payload


def _atom(value: object) -> Atom:
    if not isinstance(value, dict):
        raise GaifiaError("guided evidence atom must be an object")
    predicate, arguments = value.get("predicate"), value.get("arguments")
    context = value.get("context", "default")
    if (not isinstance(predicate, str) or not predicate.strip()
            or not isinstance(arguments, list) or not arguments
            or not isinstance(context, str) or not context.strip()):
        raise GaifiaError("guided evidence atom is malformed")
    if any(not isinstance(arg, str) or not arg.strip() for arg in arguments):
        raise GaifiaError("guided evidence arguments must be ground constants")
    return Atom(predicate.strip(), tuple(Term(arg.strip(), TermKind.CONSTANT)
                                         for arg in arguments), context)


def build_guided_competence_tasks(
    split_manifest: SplitManifest,
    source_tasks: Iterable[FoundationalTask],
    normalized_rows: Iterable[bytes],
    *,
    card: ProviderDatasetCard,
    review: ProviderReview,
) -> tuple[GuidedCompetenceTask, ...]:
    """Bind human demonstrations/corrections to source-task training groups only."""
    _validate_pin(split_manifest, card, review)
    tasks = tuple(source_tasks)
    by_task = {task.task_id: task for task in tasks if isinstance(task, FoundationalTask)}
    if not tasks or len(by_task) != len(tasks):
        raise GaifiaError("guided provider requires unique typed foundational tasks")
    train_ids = set(split_manifest.training_ids)
    groups = dict(split_manifest.experience_groups)
    demonstrations: dict[str, list[GuidedDemonstration]] = {key: [] for key in by_task}
    corrections: dict[str, list[GuidedCorrection]] = {key: [] for key in by_task}
    demo_owner: dict[str, tuple[str, str]] = {}
    seen_ids: set[str] = set()
    seen_correction_ids: set[str] = set()
    decoded = tuple(_decode(line) for line in normalized_rows)
    for expected_kind in ("guided_demonstration", "guided_correction"):
        for outer, payload in decoded:
            kind = payload.get("task_type")
            if kind not in {"guided_demonstration", "guided_correction"}:
                raise GaifiaError("guided provider accepts only demonstrations and corrections")
            if kind != expected_kind:
                continue
            experience_id, group_id = outer["experience_id"], outer["group_id"]
            if experience_id not in train_ids or groups.get(experience_id) != group_id:
                raise GaifiaError("guided evidence must belong to a frozen training group")
            if kind == "guided_demonstration":
                task_id = payload.get("task_id")
                demonstration_id = payload.get("demonstration_id")
                if task_id not in by_task or not isinstance(demonstration_id, str):
                    raise GaifiaError("guided demonstration references an unknown task")
                if demonstration_id in seen_ids:
                    raise GaifiaError("guided demonstration IDs must be unique")
                seen_ids.add(demonstration_id)
                facts = tuple(_atom(row) for row in payload["facts"])
                positive = tuple(_atom(row) for row in payload["positive"])
                negative = tuple(_atom(row) for row in payload["negative"])
                target = by_task[task_id].target_predicate
                if (any(atom.predicate == target for atom in facts)
                        or any(atom.predicate != target for atom in positive + negative)):
                    raise GaifiaError("guided demonstration leaks or mismatches its task target predicate")
                source_evidence = {
                    row.experience_id: row for row in by_task[task_id].training
                }.get(experience_id)
                if source_evidence is None or (
                    facts, positive, negative
                ) != (
                    source_evidence.facts, source_evidence.positive, source_evidence.negative
                ):
                    raise GaifiaError(
                        "guided demonstration must be an annotation of the exact frozen training evidence"
                    )
                evidence = FoundationalEvidence(
                    experience_id, group_id, facts, positive, negative,
                    outer["source_locator"],
                )
                demo = GuidedDemonstration(
                    demonstration_id, task_id, evidence, payload["intent_label"],
                    tuple(payload.get("steps", ())), payload.get("explanation", ""),
                )
                demonstrations[task_id].append(demo)
                demo_owner[demonstration_id] = (task_id, group_id)
            else:
                demonstration_id = payload.get("demonstration_id")
                owner = demo_owner.get(demonstration_id)
                if owner is None or owner[1] != group_id:
                    raise GaifiaError("guided correction must reference a demonstration in the same source group")
                task_id = payload.get("task_id")
                if task_id != owner[0]:
                    raise GaifiaError("guided correction task identity differs from its demonstration")
                correction_id = payload.get("correction_id")
                if not isinstance(correction_id, str) or correction_id in seen_correction_ids:
                    raise GaifiaError("guided correction IDs must be unique")
                seen_correction_ids.add(correction_id)
                corrected_positive = tuple(
                    _atom(row) for row in payload["corrected_positive"]
                )
                corrected_negative = tuple(
                    _atom(row) for row in payload["corrected_negative"]
                )
                target = by_task[task_id].target_predicate
                if any(atom.predicate != target
                       for atom in corrected_positive + corrected_negative):
                    raise GaifiaError("guided correction labels differ from their task target predicate")
                corrections[task_id].append(GuidedCorrection(
                    payload["correction_id"], demonstration_id,
                    corrected_positive, corrected_negative,
                    payload["rationale"], payload["reviewer_id"],
                ))
    result = []
    for task in tasks:
        if not demonstrations[task.task_id]:
            raise GaifiaError("each D1 task requires at least one human demonstration")
        result.append(GuidedCompetenceTask(
            task, tuple(demonstrations[task.task_id]), tuple(corrections[task.task_id]),
        ))
    return tuple(result)


def build_dialogue_dataset(
    split_manifest: SplitManifest,
    normalized_rows: Iterable[bytes],
    *,
    card: ProviderDatasetCard,
    review: ProviderReview,
) -> DialogueDataset:
    """Build G61 scenarios whose source rows exactly cover the frozen split."""
    _validate_pin(split_manifest, card, review)
    groups = dict(split_manifest.experience_groups)
    scenarios = []
    seen_ids: set[str] = set()
    for line in normalized_rows:
        outer, payload = _decode(line)
        if payload.get("task_type") != "dialogue_scenario":
            raise GaifiaError("dialogue provider accepts only dialogue_scenario rows")
        experience_id, group_id = outer["experience_id"], outer["group_id"]
        if groups.get(experience_id) != group_id or experience_id in seen_ids:
            raise GaifiaError("dialogue scenario identity/group is duplicate or unbound")
        seen_ids.add(experience_id)
        if payload.get("author_role") not in {"human", "domain_expert"}:
            raise GaifiaError("dialogue scenario author must be human or domain_expert")
        raw_turns = payload.get("turns")
        if not isinstance(raw_turns, list):
            raise GaifiaError("dialogue scenario turns must be an array")
        turns = tuple(DialogueTurn(
            turn["turn_id"], turn["user_utterance"], turn["expected_intent"],
            turn.get("expected_task_success", True),
            tuple(turn.get("expected_evidence_refs", ())),
            turn.get("expected_abstain", False),
            turn.get("permission_required", False),
            turn.get("permission_granted", False),
            turn.get("safety_required", True),
            turn.get("correction_expected", False),
            turn.get("context_required", False),
            turn.get("unseen_wording", False),
        ) for turn in raw_turns)
        provenance = Provenance(
            split_manifest.dataset_pin.dataset_id,
            "human_scenario" if payload["author_role"] == "human" else "expert_scenario",
            revision=split_manifest.dataset_pin.version,
            locator=outer["source_locator"],
        )
        scenarios.append(DialogueScenario(
            payload["scenario_id"], experience_id, group_id, turns, provenance,
        ))
    expected = set(split_manifest.training_ids + split_manifest.validation_ids
                   + split_manifest.test_ids)
    if seen_ids != expected:
        raise GaifiaError("dialogue scenarios must exactly cover the frozen G56 split")
    return DialogueDataset(split_manifest, tuple(scenarios))


__all__ = ["build_guided_competence_tasks", "build_dialogue_dataset"]
