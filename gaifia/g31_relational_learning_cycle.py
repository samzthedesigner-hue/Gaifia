"""G31: end-to-end relational chain learning lifecycle."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable
from .core import Atom, CognitiveRecord, GaifiaError, Provenance, ResourceBudget, RecordStatus
from .persistent_store import PersistentCognitiveStore
from .chain_induction import induce_chain_rules
from .procedure_lifecycle import (RelationalRuleAdapter, ProcedureRegistry,
    execute_procedure, promote_procedure)

@dataclass(frozen=True, slots=True)
class RelationalLearningEpisode:
    episode_id: str
    procedure_id: str
    target_predicate: str
    training_facts: tuple[Atom, ...]
    training_positive: tuple[Atom, ...]
    training_negative: tuple[Atom, ...]
    validation_facts: tuple[Atom, ...]
    validation_positive: tuple[Atom, ...]
    validation_negative: tuple[Atom, ...]
    provenance: Provenance
    min_body_length: int = 2
    max_body_length: int = 3
    domain: str = "relational_chain"

@dataclass(frozen=True, slots=True)
class RelationalLearningResult:
    experience_id: str
    procedure_id: str | None
    status: str
    stages: tuple[str, ...]
    candidate_count: int
    reason: str

def _serialize(adapter, atoms):
    return [adapter._atom(atom) for atom in atoms]

def run_relational_learning_cycle(store: PersistentCognitiveStore,
                                  episode: RelationalLearningEpisode, *,
                                  budget: ResourceBudget | None = None
                                  ) -> RelationalLearningResult:
    """Acquire labelled relational evidence, induce, validate, promote and replay."""
    adapter = RelationalRuleAdapter()
    groups = (episode.training_positive, episode.training_negative,
              episode.validation_positive, episode.validation_negative)
    if any(not group for group in (episode.training_positive, episode.validation_positive)):
        raise GaifiaError("training and validation require positive examples")
    if any(len(set(group)) != len(group) for group in groups):
        raise GaifiaError("duplicate labelled examples are not allowed")
    sets = [set(group) for group in groups]
    if any(sets[i] & sets[j] for i in range(4) for j in range(i+1,4)):
        raise GaifiaError("training and validation labels must be disjoint")
    train_atoms = (*episode.training_facts, *episode.training_positive,
                   *episode.training_negative)
    validation_atoms = (*episode.validation_facts, *episode.validation_positive,
                         *episode.validation_negative)
    train_entities = {term.name for atom in train_atoms for term in atom.arguments}
    validation_entities = {term.name for atom in validation_atoms for term in atom.arguments}
    if train_entities & validation_entities:
        raise GaifiaError("training and validation entity sets must be disjoint")
    if not episode.target_predicate.strip():
        raise GaifiaError("target predicate must be non-empty")
    budget = budget or ResourceBudget(max_steps=1_000_000,
        max_candidates=100_000, max_records=10_000, max_wall_seconds=10)
    experience_id = "experience:" + episode.procedure_id
    expected_payload = {
        "schema": 1, "domain": episode.domain,
        "target_predicate": episode.target_predicate,
        "training_facts": _serialize(adapter, episode.training_facts),
        "training_positive": _serialize(adapter, episode.training_positive),
        "training_negative": _serialize(adapter, episode.training_negative),
        "validation_facts": _serialize(adapter, episode.validation_facts),
        "validation_positive": _serialize(adapter, episode.validation_positive),
        "validation_negative": _serialize(adapter, episode.validation_negative),
        "min_body_length": episode.min_body_length,
        "max_body_length": episode.max_body_length,
        "split_policy": "disjoint_labelled_atoms",
    }
    existing = store.get(experience_id)
    if existing is not None:
        if (existing.kind != "learning_experience"
                or existing.payload != expected_payload
                or existing.provenance != episode.provenance):
            raise GaifiaError("existing relational experience does not match resume input")
    else:
        budget.consume_record()
        store.add(CognitiveRecord(experience_id, "learning_experience",
                                  expected_payload, episode.provenance))
    if store.get(episode.procedure_id) is not None:
        raise GaifiaError(f"procedure already exists: {episode.procedure_id}")
    induced = induce_chain_rules(episode.target_predicate,
        episode.training_facts, episode.training_positive,
        episode.training_negative, min_body_length=episode.min_body_length,
        max_body_length=episode.max_body_length, budget=budget)
    stages = ["experience_acquired", "candidate_induction"]
    if not induced.complete:
        stages.append("stopped_by_budget")
        return RelationalLearningResult(experience_id,None,"deferred",
            tuple(stages),len(induced.candidates),induced.stop_reason or "search incomplete")
    acceptable = [x for x in induced.candidates if x.acceptable]
    if not acceptable:
        stages.append("candidate_rejected")
        return RelationalLearningResult(experience_id,None,"not_learned",
            tuple(stages),len(induced.candidates),"no candidate fits all training labels")
    shortest = min(len(x.rule.body) for x in acceptable)
    simplest = [x for x in acceptable if len(x.rule.body) == shortest]
    if len(simplest) != 1:
        stages.append("candidate_rejected")
        return RelationalLearningResult(experience_id,None,"not_learned",
            tuple(stages),len(induced.candidates),"ambiguous minimum-length relational rules")
    rule = simplest[0].rule
    evidence = {
        "validation_facts": _serialize(adapter,episode.validation_facts),
        "positive_examples": _serialize(adapter,episode.validation_positive),
        "negative_examples": _serialize(adapter,episode.validation_negative),
    }
    stages.append("candidate_validated")
    checked = promote_procedure(store,episode.procedure_id,adapter,
        adapter.encode_rule(rule),evidence,episode.provenance,budget)
    if not checked.passed:
        stages.append("validation_rejected")
        return RelationalLearningResult(experience_id,None,"not_learned",
            tuple(stages),len(induced.candidates),checked.reason)
    stages.append("consolidated")
    registry=ProcedureRegistry(); registry.register(adapter)
    reopened=PersistentCognitiveStore(store.path)
    output=execute_procedure(reopened,episode.procedure_id,registry,
        {"facts":_serialize(adapter,episode.validation_facts)},budget)
    derived={a for a in output.facts if a.predicate==episode.target_predicate}
    if not set(episode.validation_positive).issubset(derived) or set(episode.validation_negative)&derived:
        reopened.replace_status(episode.procedure_id,RecordStatus.RETRACTED)
        stages.append("post_restart_replay_failed")
        return RelationalLearningResult(experience_id,None,"rolled_back",
            tuple(stages),len(induced.candidates),"post-restart relational replay failed")
    stages.extend(("post_restart_replay_passed","monitored_use_ready"))
    return RelationalLearningResult(experience_id,episode.procedure_id,"learned",
        tuple(stages),len(induced.candidates),
        "unique minimum-length chain passed held-out validation and restart replay")

__all__=["RelationalLearningEpisode","RelationalLearningResult","run_relational_learning_cycle"]
