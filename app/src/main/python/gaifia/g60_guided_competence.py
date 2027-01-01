"""G60: guided competence acquisition from reviewed demonstrations and corrections.

The learner consumes typed, provenance-bound relational task examples. Human
language is retained only as an explanatory annotation; it is never parsed or
executed as code. Acquisition is delegated to the G58/G31/G32 validated path.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .core import Atom, CognitiveRecord, GaifiaError, ResourceBudget, stable_digest, Provenance
from .g56_data_governance import SplitManifest
from .g58_foundational_acquisition import (
    FoundationalEvidence, FoundationalTask, FoundationalAcquisitionResult,
    run_foundational_acquisition,
)
from .persistent_store import PersistentCognitiveStore
from .procedure_lifecycle import RelationalRuleAdapter


@dataclass(frozen=True, slots=True)
class GuidedDemonstration:
    demonstration_id: str
    task_id: str
    evidence: FoundationalEvidence
    intent_label: str
    steps: tuple[str, ...] = ()
    explanation: str = ""

    def __post_init__(self) -> None:
        for name in ("demonstration_id", "task_id", "intent_label"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(f"{name} must be non-empty")
        if not isinstance(self.evidence, FoundationalEvidence):
            raise GaifiaError("demonstration requires typed foundational evidence")
        object.__setattr__(self, "steps", tuple(self.steps))
        if any(not isinstance(x, str) or not x.strip() for x in self.steps):
            raise GaifiaError("demonstration steps must be non-empty text labels")
        if not isinstance(self.explanation, str):
            raise GaifiaError("explanation must be text")


@dataclass(frozen=True, slots=True)
class GuidedCorrection:
    correction_id: str
    demonstration_id: str
    corrected_positive: tuple[Atom, ...]
    corrected_negative: tuple[Atom, ...]
    rationale: str
    reviewer_id: str

    def __post_init__(self) -> None:
        for name in ("correction_id", "demonstration_id", "rationale", "reviewer_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(f"{name} must be non-empty")
        for name in ("corrected_positive", "corrected_negative"):
            rows = tuple(getattr(self, name))
            if any(not isinstance(x, Atom) for x in rows):
                raise GaifiaError(f"{name} must contain typed atoms")
            object.__setattr__(self, name, rows)
        if not self.corrected_positive:
            raise GaifiaError("a correction must retain at least one positive target")
        if set(self.corrected_positive) & set(self.corrected_negative):
            raise GaifiaError("correction labels contradict one another")


@dataclass(frozen=True, slots=True)
class GuidedCompetenceTask:
    task: FoundationalTask
    demonstrations: tuple[GuidedDemonstration, ...]
    corrections: tuple[GuidedCorrection, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "demonstrations", tuple(self.demonstrations))
        object.__setattr__(self, "corrections", tuple(self.corrections))
        if not self.demonstrations:
            raise GaifiaError("guided task requires at least one demonstration")
        if len({x.demonstration_id for x in self.demonstrations}) != len(self.demonstrations):
            raise GaifiaError("demonstration IDs must be unique")
        if any(x.task_id != self.task.task_id for x in self.demonstrations):
            raise GaifiaError("demonstration belongs to a different task")
        known = {x.demonstration_id for x in self.demonstrations}
        if any(x.demonstration_id not in known for x in self.corrections):
            raise GaifiaError("correction references an unknown demonstration")
        if len({x.correction_id for x in self.corrections}) != len(self.corrections):
            raise GaifiaError("correction IDs must be unique")


@dataclass(frozen=True, slots=True)
class GuidedCompetenceResult:
    acquisition: FoundationalAcquisitionResult
    demonstration_count: int
    correction_count: int
    guidance_digest: str


def run_guided_competence(
    store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    tasks: Iterable[GuidedCompetenceTask],
    *,
    budget: ResourceBudget | None = None,
    max_tasks: int = 1000,
) -> GuidedCompetenceResult:
    """Validate guidance, apply explicit corrections, then acquire via G58.

    Only demonstrations tied to the train partition are permitted. The task's
    validation examples remain separate G56 validation evidence. Corrections
    replace the labels of their referenced demonstration; they do not silently
    convert an incorrect model guess into ground truth.
    """
    if not split_manifest.verify():
        raise GaifiaError("guided competence requires a verified split manifest")
    rows = tuple(tasks)
    if not rows or len(rows) > max_tasks:
        raise GaifiaError("guided task batch is empty or exceeds max_tasks")
    if any(not isinstance(x, GuidedCompetenceTask) for x in rows):
        raise GaifiaError("all rows must be GuidedCompetenceTask records")
    demos = [d for task in rows for d in task.demonstrations]
    corrections = [c for task in rows for c in task.corrections]
    if len({d.demonstration_id for d in demos}) != len(demos):
        raise GaifiaError("demonstration IDs must be globally unique")
    if len({c.correction_id for c in corrections}) != len(corrections):
        raise GaifiaError("correction IDs must be globally unique")
    train_ids = set(split_manifest.training_ids)
    groups = dict(split_manifest.experience_groups)
    for d in demos:
        evidence = d.evidence
        if evidence.experience_id not in train_ids:
            raise GaifiaError("guided demonstrations must belong to the training split")
        if groups.get(evidence.experience_id) != evidence.group_id:
            raise GaifiaError("demonstration source group does not match the pinned split")
    corrected: dict[str, GuidedCorrection] = {}
    for correction in corrections:
        if correction.demonstration_id in corrected:
            raise GaifiaError("a demonstration may have only one active correction per batch")
        corrected[correction.demonstration_id] = correction

    rebuilt_tasks = []
    guidance_rows = []
    for item in rows:
        demo_by_id = {d.demonstration_id: d for d in item.demonstrations}
        train_evidence = []
        for d in item.demonstrations:
            correction = corrected.get(d.demonstration_id)
            evidence = d.evidence
            if correction:
                evidence = FoundationalEvidence(
                    evidence.experience_id, evidence.group_id, evidence.facts,
                    correction.corrected_positive, correction.corrected_negative,
                    evidence.source_locator,
                )
            train_evidence.append(evidence)
            guidance_rows.append({
                "demonstration_id": d.demonstration_id, "task_id": d.task_id,
                "experience_id": evidence.experience_id,
                "intent_label": d.intent_label, "steps": d.steps,
                "explanation": d.explanation,
                "correction_id": correction.correction_id if correction else None,
                "correction_digest": stable_digest(correction) if correction else None,
                "correction_rationale": correction.rationale if correction else None,
                "correction_reviewer": correction.reviewer_id if correction else None,
                "corrected_positive": [RelationalRuleAdapter._atom(a) for a in correction.corrected_positive] if correction else [],
                "corrected_negative": [RelationalRuleAdapter._atom(a) for a in correction.corrected_negative] if correction else [],
            })
        # Keep validation strictly held out; it cannot be supplied as a demonstration.
        if {x.experience_id for x in train_evidence} & {
            x.experience_id for x in item.task.validation
        }:
            raise GaifiaError("guided demonstration leaks into validation evidence")
        rebuilt_tasks.append(FoundationalTask(
            item.task.task_id, item.task.procedure_id, item.task.domain,
            item.task.target_predicate, item.task.family, tuple(train_evidence),
            item.task.validation, item.task.min_body_length,
            item.task.max_body_length, item.task.branching_body_length,
            item.task.max_variables,
        ))

    acquisition = run_foundational_acquisition(
        store, split_manifest, tuple(rebuilt_tasks), budget=budget, max_tasks=max_tasks
    )
    pin = split_manifest.dataset_pin
    provenance = Provenance(pin.dataset_id, "guided_human_demonstration",
                            revision=pin.version, locator=pin.source_url)
    for row in guidance_rows:
        rid = "guided-demonstration:" + row["demonstration_id"]
        payload = {"schema": 1, **row, "split_manifest_digest": split_manifest.digest}
        existing = store.get(rid)
        if existing is not None:
            if existing.kind != "guided_demonstration" or existing.payload != payload:
                raise GaifiaError("existing demonstration record differs from resume input")
        else:
            store.add(CognitiveRecord(rid, "guided_demonstration", payload, provenance))
    for correction in corrections:
        correction_record_id = "guided-correction:" + correction.correction_id
        correction_payload = {
            "schema": 1, "correction_id": correction.correction_id,
            "demonstration_id": correction.demonstration_id,
            "rationale": correction.rationale, "reviewer_id": correction.reviewer_id,
            "corrected_positive": [RelationalRuleAdapter._atom(a) for a in correction.corrected_positive],
            "corrected_negative": [RelationalRuleAdapter._atom(a) for a in correction.corrected_negative],
            "split_manifest_digest": split_manifest.digest,
        }
        existing = store.get(correction_record_id)
        if existing is not None:
            if existing.kind != "guided_correction" or existing.payload != correction_payload:
                raise GaifiaError("existing correction record differs from resume input")
        else:
            store.add(CognitiveRecord(correction_record_id, "guided_correction",
                                      correction_payload, provenance))
    return GuidedCompetenceResult(
        acquisition, len(demos), len(corrections),
        stable_digest({"split": split_manifest.digest, "guidance": guidance_rows}),
    )


__all__ = ["GuidedDemonstration", "GuidedCorrection", "GuidedCompetenceTask",
           "GuidedCompetenceResult", "run_guided_competence"]
