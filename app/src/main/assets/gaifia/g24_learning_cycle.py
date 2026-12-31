"""G24: first unified, bounded experience-to-competence training cycle.

This is an orchestration layer over the existing G14 learner, G15 persistent
state and G17 procedure lifecycle. It is a real narrow training loop, not a
general intelligence or a broad-domain learner.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .arithmetic_induction import (
    ArithmeticExample, induce_arithmetic_procedures,
)
from .core import (
    CognitiveRecord, GaifiaError, Provenance, ResourceBudget,
)
from .persistent_store import PersistentCognitiveStore
from .procedure_lifecycle import (
    ArithmeticExpressionAdapter, ProcedureRegistry, execute_procedure,
    promote_procedure,
)
from .procedure_memory import _encode


@dataclass(frozen=True, slots=True)
class LearningCycleResult:
    experience_id: str
    procedure_id: str | None
    status: str
    stages: tuple[str, ...]
    training_count: int
    validation_count: int
    candidate_count: int
    reason: str


def run_arithmetic_learning_cycle(
    store: PersistentCognitiveStore,
    procedure_id: str,
    training_examples: Iterable[ArithmeticExample],
    validation_examples: Iterable[ArithmeticExample],
    provenance: Provenance,
    *,
    max_operators: int = 2,
    constants: tuple[int, ...] = (-1, 0, 1, 2),
    max_abs_value: int = 1_000_000,
    budget: ResourceBudget | None = None,
) -> LearningCycleResult:
    """Acquire examples, induce a candidate, validate, persist and replay it.

    Training and validation inputs must be disjoint. Experience is retained
    even when no candidate can safely be promoted. Candidate code is never
    generated or executed: only G14's structured expression grammar is used.
    """
    training = tuple(training_examples)
    validation = tuple(validation_examples)
    if not training or not validation:
        raise GaifiaError("training and validation examples are required")
    train_keys = {(x.x, x.y) for x in training}
    valid_keys = {(x.x, x.y) for x in validation}
    if len(train_keys) != len(training) or len(valid_keys) != len(validation):
        raise GaifiaError("duplicate examples are not allowed")
    if train_keys & valid_keys:
        raise GaifiaError("training and validation inputs must be disjoint")
    if store.get(procedure_id) is not None:
        raise GaifiaError(f"procedure already exists: {procedure_id}")

    budget = budget or ResourceBudget(
        max_steps=1_000_000, max_candidates=10_000, max_records=10_000
    )
    experience_id = f"experience:{procedure_id}"
    expected_payload = {
        "schema": 1,
        "domain": "arithmetic",
        "training": [{"x": e.x, "y": e.y, "output": e.output}
                     for e in training],
        "validation": [{"x": e.x, "y": e.y, "output": e.output}
                       for e in validation],
        "split_policy": "disjoint_input_pairs",
    }
    existing_experience = store.get(experience_id)
    if existing_experience is not None:
        # A process may stop after durable acquisition but before promotion.
        # Resume only when the persisted source experience is byte-for-byte
        # equivalent in meaning and provenance; never overwrite changed input.
        if (existing_experience.kind != "learning_experience"
                or existing_experience.payload != expected_payload
                or existing_experience.provenance != provenance):
            raise GaifiaError(
                f"existing experience does not match resume input: {experience_id}"
            )
    else:
        budget.consume_record()
        store.add(CognitiveRecord(
            record_id=experience_id,
            kind="learning_experience",
            payload=expected_payload,
            provenance=provenance,
        ))

    stages = ["experience_acquired"]

    stages.append("candidate_induction")
    induced = induce_arithmetic_procedures(
        training, max_operators=max_operators, constants=constants,
        max_abs_value=max_abs_value, budget=budget,
    )
    if not induced.complete:
        stages.append("stopped_by_budget")
        return LearningCycleResult(
            experience_id, None, "deferred", tuple(stages), len(training),
            len(validation), len(induced.candidates),
            induced.stop_reason or "induction incomplete",
        )
    if induced.selected is None:
        stages.append("candidate_rejected")
        reason = ("ambiguous minimum-complexity candidates" if induced.ambiguous
                  else "no exact candidate fits training evidence")
        return LearningCycleResult(
            experience_id, None, "not_learned", tuple(stages), len(training),
            len(validation), len(induced.candidates), reason,
        )

    stages.append("candidate_validated")
    adapter = ArithmeticExpressionAdapter()
    evidence = {
        "validation_examples": [
            {"x": e.x, "y": e.y, "output": e.output} for e in validation
        ],
        "max_abs_value": max_abs_value,
    }
    checked = promote_procedure(
        store, procedure_id, adapter, _encode(induced.selected), evidence,
        provenance, budget,
    )
    if not checked.passed:
        stages.append("validation_rejected")
        return LearningCycleResult(
            experience_id, None, "not_learned", tuple(stages), len(training),
            len(validation), len(induced.candidates), checked.reason,
        )

    stages.append("consolidated")
    registry = ProcedureRegistry()
    registry.register(adapter)
    # Re-open from disk to ensure the promoted competence survives a restart.
    reopened = PersistentCognitiveStore(store.path)
    for example in validation:
        budget.consume_steps()
        prediction = execute_procedure(
            reopened, procedure_id, registry,
            {"x": example.x, "y": example.y,
             "max_abs_value": max_abs_value},
            budget,
        )
        if prediction != example.output:
            reopened.replace_status(
                procedure_id,
                __import__("gaifia.core", fromlist=["RecordStatus"]).RecordStatus.RETRACTED,
            )
            stages.append("post_restart_replay_failed")
            return LearningCycleResult(
                experience_id, None, "rolled_back", tuple(stages),
                len(training), len(validation), len(induced.candidates),
                "post-restart replay disagreed with held-out validation",
            )
    stages.append("post_restart_replay_passed")
    stages.append("monitored_use_ready")
    return LearningCycleResult(
        experience_id, procedure_id, "learned", tuple(stages), len(training),
        len(validation), len(induced.candidates),
        "unique bounded candidate passed disjoint validation and restart replay",
    )


__all__ = ["LearningCycleResult", "run_arithmetic_learning_cycle"]
