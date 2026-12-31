"""G32: branching relational experience-to-procedure lifecycle."""
from __future__ import annotations
from dataclasses import dataclass
from .core import Atom, CognitiveRecord, GaifiaError, Provenance, ResourceBudget, RecordStatus
from .persistent_store import PersistentCognitiveStore
from .branching_induction import induce_branching_rules
from .procedure_lifecycle import RelationalRuleAdapter, ProcedureRegistry, execute_procedure, promote_procedure

@dataclass(frozen=True, slots=True)
class BranchingRelationalLearningEpisode:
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
    body_length: int = 3
    max_variables: int = 3
    domain: str = "relational_branching"

@dataclass(frozen=True, slots=True)
class BranchingRelationalLearningResult:
    experience_id: str
    procedure_id: str | None
    status: str
    stages: tuple[str, ...]
    candidate_count: int
    reason: str

def run_branching_relational_learning_cycle(store: PersistentCognitiveStore,
        episode: BranchingRelationalLearningEpisode, *,
        budget: ResourceBudget | None = None) -> BranchingRelationalLearningResult:
    """Induce a connected relational graph, validate on disjoint entities, persist and replay."""
    adapter = RelationalRuleAdapter()
    groups=(episode.training_positive,episode.training_negative,
            episode.validation_positive,episode.validation_negative)
    if not episode.training_positive or not episode.validation_positive:
        raise GaifiaError("training and validation require positive examples")
    if any(len(set(g)) != len(g) for g in groups):
        raise GaifiaError("duplicate labelled examples are not allowed")
    sets=[set(g) for g in groups]
    if any(sets[i] & sets[j] for i in range(4) for j in range(i+1,4)):
        raise GaifiaError("training and validation labels must be disjoint")
    train=(*episode.training_facts,*episode.training_positive,*episode.training_negative)
    valid=(*episode.validation_facts,*episode.validation_positive,*episode.validation_negative)
    train_entities={t.name for a in train for t in a.arguments}
    valid_entities={t.name for a in valid for t in a.arguments}
    if train_entities & valid_entities:
        raise GaifiaError("training and validation entity sets must be disjoint")
    if any(a.predicate == episode.target_predicate for a in episode.training_facts+episode.validation_facts):
        raise GaifiaError("target predicate leakage in facts")
    budget=budget or ResourceBudget(max_steps=2_000_000,max_candidates=100_000,max_records=10_000,max_wall_seconds=15)
    experience_id="experience:"+episode.procedure_id
    payload={"schema":1,"domain":episode.domain,"target_predicate":episode.target_predicate,
      "training_facts":[adapter._atom(a) for a in episode.training_facts],
      "training_positive":[adapter._atom(a) for a in episode.training_positive],
      "training_negative":[adapter._atom(a) for a in episode.training_negative],
      "validation_facts":[adapter._atom(a) for a in episode.validation_facts],
      "validation_positive":[adapter._atom(a) for a in episode.validation_positive],
      "validation_negative":[adapter._atom(a) for a in episode.validation_negative],
      "body_length":episode.body_length,"max_variables":episode.max_variables,
      "split_policy":"disjoint_labelled_atoms_and_entities"}
    old=store.get(experience_id)
    if old:
        if old.kind!="learning_experience" or old.payload!=payload or old.provenance!=episode.provenance:
            raise GaifiaError("existing branching experience does not match resume input")
    else:
        budget.consume_record()
        store.add(CognitiveRecord(experience_id,"learning_experience",payload,episode.provenance))
    if store.get(episode.procedure_id):
        raise GaifiaError(f"procedure already exists: {episode.procedure_id}")
    induced=induce_branching_rules(episode.target_predicate,episode.training_facts,
      episode.training_positive,episode.training_negative,body_length=episode.body_length,
      max_variables=episode.max_variables,budget=budget)
    stages=["experience_acquired","branching_candidate_induction"]
    if not induced.complete:
        return BranchingRelationalLearningResult(experience_id,None,"deferred",
          tuple(stages+["stopped_by_budget"]),len(induced.candidates),induced.stop_reason or "search incomplete")
    accepted=[x for x in induced.candidates if x.acceptable]
    if not accepted:
        return BranchingRelationalLearningResult(experience_id,None,"not_learned",
          tuple(stages+["candidate_rejected"]),len(induced.candidates),"no branching rule fits all training labels")
    # Prefer the smallest body; reject ties rather than choosing by incidental enumeration order.
    shortest=min(len(x.rule.body) for x in accepted)
    simplest=[x for x in accepted if len(x.rule.body)==shortest]
    # Collapse alpha-equivalent rules (different variable names/body enumeration)
    # before applying the ambiguity policy. Head argument order anchors X0/X1;
    # remaining variables are assigned by a deterministic body traversal.
    def signature(candidate):
        rule=candidate.rule
        names={rule.head.arguments[0].name:0,rule.head.arguments[1].name:1}
        body=[]
        for atom in sorted(rule.body,key=lambda a:(a.predicate,
                tuple((names.get(t.name,99),t.type_name) for t in a.arguments))):
            args=[]
            for term in atom.arguments:
                if term.name not in names: names[term.name]=len(names)
                args.append((names[term.name],term.type_name))
            body.append((atom.predicate,tuple(args)))
        return (rule.head.predicate,tuple(body))
    unique={}
    for candidate in simplest:
        unique.setdefault(signature(candidate),candidate)
    if len(unique)!=1:
        return BranchingRelationalLearningResult(experience_id,None,"not_learned",
          tuple(stages+["candidate_rejected"]),len(induced.candidates),"ambiguous minimum-size branching rules")
    rule=next(iter(unique.values())).rule
    evidence={"validation_facts":[adapter._atom(a) for a in episode.validation_facts],
      "positive_examples":[adapter._atom(a) for a in episode.validation_positive],
      "negative_examples":[adapter._atom(a) for a in episode.validation_negative]}
    checked=promote_procedure(store,episode.procedure_id,adapter,adapter.encode_rule(rule),
      evidence,episode.provenance,budget)
    if not checked.passed:
        return BranchingRelationalLearningResult(experience_id,None,"not_learned",
          tuple(stages+["validation_rejected"]),len(induced.candidates),checked.reason)
    stages.extend(["candidate_validated","consolidated"])
    registry=ProcedureRegistry(); registry.register(adapter)
    reopened=PersistentCognitiveStore(store.path)
    output=execute_procedure(reopened,episode.procedure_id,registry,
      {"facts":[adapter._atom(a) for a in episode.validation_facts]},budget)
    derived=set(output.facts)
    if not set(episode.validation_positive).issubset(derived) or set(episode.validation_negative)&derived:
        reopened.replace_status(episode.procedure_id,RecordStatus.RETRACTED)
        return BranchingRelationalLearningResult(experience_id,None,"rolled_back",
          tuple(stages+["post_restart_replay_failed"]),len(induced.candidates),"post-restart branching replay failed")
    return BranchingRelationalLearningResult(experience_id,episode.procedure_id,"learned",
      tuple(stages+["post_restart_replay_passed","monitored_use_ready"]),len(induced.candidates),
      "unique minimum-size connected branching rule passed held-out validation and restart replay")

__all__=["BranchingRelationalLearningEpisode","BranchingRelationalLearningResult","run_branching_relational_learning_cycle"]
