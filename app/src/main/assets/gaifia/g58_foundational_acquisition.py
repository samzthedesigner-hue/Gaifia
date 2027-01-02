"""G58: provenance-bound foundational acquisition over approved curricula.

G58 turns reviewed, typed annotations tied to G56 split IDs into executable
learning episodes and routes them through existing validated G31/G32 learners.
It does not parse arbitrary prose or treat raw text as acquired competence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal

from .core import Atom, CognitiveRecord, GaifiaError, Provenance, ResourceBudget, stable_digest
from .g25_curriculum import DOMAINS
from .g31_relational_learning_cycle import (
    RelationalLearningEpisode, RelationalLearningResult,
    run_relational_learning_cycle,
)
from .g32_branching_learning_cycle import (
    BranchingRelationalLearningEpisode, BranchingRelationalLearningResult,
    run_branching_relational_learning_cycle,
)
from .g56_data_governance import SplitManifest
from .persistent_store import PersistentCognitiveStore


LearningFamily = Literal["chain", "branching"]


@dataclass(frozen=True, slots=True)
class FoundationalEvidence:
    """A reviewed structured annotation anchored to one approved source row."""
    experience_id: str
    group_id: str
    facts: tuple[Atom, ...]
    positive: tuple[Atom, ...]
    negative: tuple[Atom, ...] = ()
    source_locator: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.experience_id, str) or not self.experience_id.strip():
            raise GaifiaError("foundational evidence requires an experience ID")
        if not isinstance(self.group_id, str) or not self.group_id.strip():
            raise GaifiaError("foundational evidence requires a source group ID")
        for name in ("facts", "positive", "negative"):
            values = tuple(getattr(self, name))
            if any(not isinstance(atom, Atom) for atom in values):
                raise GaifiaError(f"{name} must contain typed relational atoms")
            object.__setattr__(self, name, values)
        if not self.positive:
            raise GaifiaError("each foundational evidence item requires positive evidence")


@dataclass(frozen=True, slots=True)
class FoundationalTask:
    task_id: str
    procedure_id: str
    domain: str
    target_predicate: str
    family: LearningFamily
    training: tuple[FoundationalEvidence, ...]
    validation: tuple[FoundationalEvidence, ...]
    min_body_length: int = 2
    max_body_length: int = 3
    branching_body_length: int = 3
    max_variables: int = 3

    def __post_init__(self) -> None:
        for name in ("task_id", "procedure_id", "target_predicate"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(f"{name} must be non-empty")
        if self.domain not in DOMAINS:
            raise GaifiaError(f"unsupported foundational domain: {self.domain}")
        if self.family not in ("chain", "branching"):
            raise GaifiaError("family must be 'chain' or 'branching'")
        object.__setattr__(self, "training", tuple(self.training))
        object.__setattr__(self, "validation", tuple(self.validation))
        if not self.training or not self.validation:
            raise GaifiaError("foundational task requires train and validation evidence")
        if len({x.experience_id for x in self.training}) != len(self.training):
            raise GaifiaError("duplicate training evidence IDs")
        if len({x.experience_id for x in self.validation}) != len(self.validation):
            raise GaifiaError("duplicate validation evidence IDs")
        if self.min_body_length < 1 or self.max_body_length < self.min_body_length:
            raise GaifiaError("invalid relational chain length bounds")
        if self.branching_body_length < 2 or self.max_variables < 2:
            raise GaifiaError("invalid branching learner bounds")


@dataclass(frozen=True, slots=True)
class FoundationalTaskResult:
    task_id: str
    domain: str
    family: str
    status: str
    procedure_id: str | None
    candidate_count: int
    stages: tuple[str, ...]
    reason: str


@dataclass(frozen=True, slots=True)
class FoundationalAcquisitionResult:
    dataset_id: str
    dataset_version: str
    split_manifest_digest: str
    task_results: tuple[FoundationalTaskResult, ...]

    @property
    def learned(self) -> tuple[str, ...]:
        return tuple(x.task_id for x in self.task_results if x.status == "learned")

    @property
    def deferred(self) -> tuple[str, ...]:
        return tuple(x.task_id for x in self.task_results if x.status == "deferred")


def _validate_task_against_split(task: FoundationalTask, split: SplitManifest) -> None:
    if task.domain != split.dataset_pin.domain:
        raise GaifiaError("foundational task domain differs from its pinned dataset domain")
    if not split.verify():
        raise GaifiaError("foundational acquisition requires a verified split manifest")
    if any(not isinstance(row, FoundationalEvidence) for row in task.training + task.validation):
        raise GaifiaError("task evidence must use FoundationalEvidence records")
    train_ids = set(split.training_ids)
    valid_ids = set(split.validation_ids)
    group_assignments = dict(split.group_assignments)
    experience_groups = dict(split.experience_groups)
    used: set[str] = set()
    for expected, rows, allowed in (
        ("train", task.training, train_ids),
        ("validation", task.validation, valid_ids),
    ):
        for row in rows:
            if row.experience_id not in allowed:
                raise GaifiaError(
                    f"{row.experience_id} is not assigned to the {expected} split"
                )
            if row.experience_id in used:
                raise GaifiaError("an experience ID is reused across task splits")
            used.add(row.experience_id)
            if experience_groups.get(row.experience_id) != row.group_id:
                raise GaifiaError("experience ID is not bound to the supplied source group")
            if group_assignments.get(row.group_id) != expected:
                raise GaifiaError("evidence group does not match its pinned split")
            for atom in row.facts:
                if atom.predicate == task.target_predicate:
                    raise GaifiaError("target predicate leakage in foundational facts")


def run_foundational_acquisition(
    store: PersistentCognitiveStore,
    split_manifest: SplitManifest,
    tasks: Iterable[FoundationalTask],
    *,
    budget: ResourceBudget | None = None,
    max_tasks: int = 10_000,
) -> FoundationalAcquisitionResult:
    """Learn validated structured foundations from pinned, group-separated evidence.

    Each task is a separately validated concept/procedure acquisition. Training
    and validation evidence IDs must belong to the corresponding G56 partitions;
    G31/G32 additionally enforce entity-disjoint held-out validation and replay.
    A shared budget, when supplied, bounds the complete acquisition batch.
    """
    if not split_manifest.verify():
        raise GaifiaError("split manifest integrity verification failed")
    if isinstance(max_tasks, bool) or not isinstance(max_tasks, int) or max_tasks < 1:
        raise GaifiaError("max_tasks must be a positive integer")
    rows = tuple(tasks)
    if not rows or len(rows) > max_tasks:
        raise GaifiaError("task batch is empty or exceeds max_tasks")
    if any(not isinstance(row, FoundationalTask) for row in rows):
        raise GaifiaError("all acquisition tasks must be FoundationalTask records")
    if len({x.task_id for x in rows}) != len(rows):
        raise GaifiaError("foundational task IDs must be unique")
    if len({x.procedure_id for x in rows}) != len(rows):
        raise GaifiaError("foundational procedure IDs must be unique")

    pin = split_manifest.dataset_pin
    provenance = Provenance(
        source_id=pin.dataset_id,
        source_kind="reviewed_dataset_annotation",
        revision=pin.version,
        locator=pin.source_url,
    )
    results: list[FoundationalTaskResult] = []
    for task in rows:
        _validate_task_against_split(task, split_manifest)
        source_payload = {
            "schema": 1, "dataset_id": pin.dataset_id,
            "dataset_version": pin.version,
            "dataset_fingerprint": pin.content_fingerprint,
            "split_manifest_digest": split_manifest.digest,
            "task_id": task.task_id, "domain": task.domain,
            "family": task.family, "target_predicate": task.target_predicate,
            "training_evidence": [
                {"experience_id": row.experience_id, "group_id": row.group_id,
                 "source_locator": row.source_locator,
                 "annotation_digest": stable_digest({
                     "facts": row.facts, "positive": row.positive, "negative": row.negative})}
                for row in task.training
            ],
            "validation_evidence": [
                {"experience_id": row.experience_id, "group_id": row.group_id,
                 "source_locator": row.source_locator,
                 "annotation_digest": stable_digest({
                     "facts": row.facts, "positive": row.positive, "negative": row.negative})}
                for row in task.validation
            ],
            "training_entities": sorted({term.name for row in task.training
                for atom in row.facts + row.positive + row.negative for term in atom.arguments}),
            "validation_entities": sorted({term.name for row in task.validation
                for atom in row.facts + row.positive + row.negative for term in atom.arguments}),
        }
        source_record_id = "foundation-source:" + task.procedure_id
        existing_source = store.get(source_record_id)
        if existing_source is not None:
            if (existing_source.kind != "foundation_source_manifest"
                    or existing_source.payload != source_payload
                    or existing_source.provenance != provenance):
                raise GaifiaError("existing foundational source manifest differs from resume input")
        else:
            if budget is not None:
                budget.consume_record()
            store.add(CognitiveRecord(source_record_id,
                "foundation_source_manifest", source_payload, provenance))
        train_facts = tuple(atom for row in task.training for atom in row.facts)
        train_positive = tuple(atom for row in task.training for atom in row.positive)
        train_negative = tuple(atom for row in task.training for atom in row.negative)
        validation_facts = tuple(atom for row in task.validation for atom in row.facts)
        validation_positive = tuple(atom for row in task.validation for atom in row.positive)
        validation_negative = tuple(atom for row in task.validation for atom in row.negative)
        if task.family == "chain":
            episode = RelationalLearningEpisode(
                task.task_id, task.procedure_id, task.target_predicate,
                train_facts, train_positive, train_negative,
                validation_facts, validation_positive, validation_negative,
                provenance, task.min_body_length, task.max_body_length,
                domain=task.domain,
            )
            result: RelationalLearningResult | BranchingRelationalLearningResult = (
                run_relational_learning_cycle(store, episode, budget=budget)
            )
        else:
            episode = BranchingRelationalLearningEpisode(
                task.task_id, task.procedure_id, task.target_predicate,
                train_facts, train_positive, train_negative,
                validation_facts, validation_positive, validation_negative,
                provenance, task.branching_body_length, task.max_variables,
                domain=task.domain,
            )
            result = run_branching_relational_learning_cycle(
                store, episode, budget=budget
            )
        results.append(FoundationalTaskResult(
            task.task_id, task.domain, task.family, result.status,
            result.procedure_id, result.candidate_count, result.stages,
            result.reason,
        ))
    return FoundationalAcquisitionResult(
        pin.dataset_id, pin.version, split_manifest.digest, tuple(results)
    )


__all__ = [
    "FoundationalAcquisitionResult", "FoundationalEvidence",
    "FoundationalTask", "FoundationalTaskResult", "run_foundational_acquisition",
]
