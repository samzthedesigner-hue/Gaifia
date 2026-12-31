"""G29: end-to-end learning lifecycle for G28 n-ary procedures."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable
from .core import CognitiveRecord, GaifiaError, Provenance, ResourceBudget, RecordStatus
from .persistent_store import PersistentCognitiveStore
from .g28_nary_induction import NaryExample, induce_nary_procedure
from .procedure_lifecycle import (NaryExpressionAdapter, ProcedureRegistry,
    execute_procedure, promote_procedure)

@dataclass(frozen=True, slots=True)
class NaryLearningEpisode:
    """Typed n-ary curriculum episode accepted by the G30 session runner."""
    episode_id: str
    procedure_id: str
    training: tuple[NaryExample, ...]
    validation: tuple[NaryExample, ...]
    provenance: Provenance
    max_operators: int = 2
    constants: tuple[int, ...] = ()
    max_abs_value: int = 1_000_000

@dataclass(frozen=True, slots=True)
class NaryLearningResult:
    experience_id: str
    procedure_id: str | None
    status: str
    stages: tuple[str, ...]
    training_count: int
    validation_count: int
    candidate_count: int
    reason: str

def run_nary_learning_cycle(store: PersistentCognitiveStore, procedure_id: str,
                            training_examples: Iterable[NaryExample],
                            validation_examples: Iterable[NaryExample],
                            provenance: Provenance, *,
                            max_operators: int = 2,
                            constants: tuple[int, ...] = (),
                            max_abs_value: int = 1_000_000,
                            budget: ResourceBudget | None = None
                            ) -> NaryLearningResult:
    """Acquire n-ary examples, induce, validate, promote, reopen and replay."""
    training, validation = tuple(training_examples), tuple(validation_examples)
    if not training or not validation:
        raise GaifiaError("training and validation examples are required")
    train_keys, valid_keys = {x.inputs for x in training}, {x.inputs for x in validation}
    if len(train_keys) != len(training) or len(valid_keys) != len(validation):
        raise GaifiaError("duplicate examples are not allowed")
    if train_keys & valid_keys:
        raise GaifiaError("training and validation inputs must be disjoint")
    arity = len(training[0].inputs)
    if any(len(x.inputs) != arity for x in training + validation):
        raise GaifiaError("all examples must use the same input arity")
    budget = budget or ResourceBudget(max_steps=1_000_000,
        max_candidates=100_000, max_records=10_000, max_wall_seconds=10)
    experience_id = "experience:" + procedure_id
    expected_payload = {
        "schema": 1, "domain": "nary_integer_function", "arity": arity,
        "training": [{"inputs": list(x.inputs), "output": x.output} for x in training],
        "validation": [{"inputs": list(x.inputs), "output": x.output} for x in validation],
        "split_policy": "disjoint_input_tuples",
    }
    existing = store.get(experience_id)
    if existing is not None:
        if (existing.kind != "learning_experience"
                or existing.payload != expected_payload
                or existing.provenance != provenance):
            raise GaifiaError("existing n-ary experience does not match resume input")
    else:
        budget.consume_record()
        store.add(CognitiveRecord(experience_id, "learning_experience",
                                  expected_payload, provenance))
    if store.get(procedure_id) is not None:
        raise GaifiaError(f"procedure already exists: {procedure_id}")
    stages = ["experience_acquired", "candidate_induction"]
    induced = induce_nary_procedure(training, max_operators=max_operators,
        constants=constants, max_abs_value=max_abs_value, budget=budget)
    if not induced.complete:
        stages.append("stopped_by_budget")
        return NaryLearningResult(experience_id, None, "deferred",
            tuple(stages), len(training), len(validation), len(induced.candidates),
            induced.stop_reason or "n-ary induction incomplete")
    if induced.selected is None:
        stages.append("candidate_rejected")
        reason = ("ambiguous minimum-complexity candidates" if induced.ambiguous
                  else "no exact candidate fits training evidence")
        return NaryLearningResult(experience_id, None, "not_learned",
            tuple(stages), len(training), len(validation), len(induced.candidates), reason)
    adapter = NaryExpressionAdapter()
    payload = adapter.encode(induced.selected)
    evidence = {"validation_examples": [
        {"inputs": list(x.inputs), "output": x.output} for x in validation],
        "max_abs_value": max_abs_value}
    stages.append("candidate_validated")
    checked = promote_procedure(store, procedure_id, adapter, payload,
                                evidence, provenance, budget)
    if not checked.passed:
        stages.append("validation_rejected")
        return NaryLearningResult(experience_id, None, "not_learned",
            tuple(stages), len(training), len(validation), len(induced.candidates),
            checked.reason)
    stages.append("consolidated")
    registry = ProcedureRegistry()
    registry.register(adapter)
    reopened = PersistentCognitiveStore(store.path)
    for example in validation:
        prediction = execute_procedure(reopened, procedure_id, registry,
            {"inputs": list(example.inputs), "max_abs_value": max_abs_value}, budget)
        if prediction != example.output:
            reopened.replace_status(procedure_id, RecordStatus.RETRACTED)
            stages.append("post_restart_replay_failed")
            return NaryLearningResult(experience_id, None, "rolled_back",
                tuple(stages), len(training), len(validation), len(induced.candidates),
                "post-restart replay disagreed with held-out validation")
    stages.extend(("post_restart_replay_passed", "monitored_use_ready"))
    return NaryLearningResult(experience_id, procedure_id, "learned",
        tuple(stages), len(training), len(validation), len(induced.candidates),
        "unique n-ary candidate passed held-out validation and restart replay")

__all__ = ["NaryLearningEpisode", "NaryLearningResult", "run_nary_learning_cycle"]
