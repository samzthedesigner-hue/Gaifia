"""Integrated G35-G53 developmental stage curriculum.

Each stage invokes its real cognitive module over disjoint, deterministic
training/validation/final-test episodes. Results are persisted as provisional
or validated cognitive proposals with provenance; stage tests alone never
promote a capability. This is an on-device curriculum, not a cloud trainer.
"""
from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any

from .core import (Atom, CognitiveRecord, Provenance, ResourceBudget,
                   Term, TermKind, stable_digest)
from .persistent_store import PersistentCognitiveStore


STAGE_REVISION = "g35-g53-phone-curriculum-v4"

STAGE_MODULES = {
    "G35": ("g35_operation_runtime",),
    "G36": ("operation_catalog",),
    "G37": ("cognitive_controller",),
    "G38": ("cognitive_workspace",),
    "G39": ("memory_consolidation",),
    "G40": ("adaptive_planning",),
    "G41": ("concept_discovery",),
    "G42": ("concept_alignment",),
    "G43": ("analogical_transfer",),
    "G44": ("compositional_concepts",),
    "G45": ("representation_construction",),
    "G46": ("representation_evaluation",),
    "G47": ("experience_representation",),
    "G48": ("temporal_motifs",),
    "G49": ("temporal_role_patterns",),
    "G50": ("event_structure_discovery",),
    "G51": ("nonlocal_event_dependencies",),
    "G52": ("competing_explanations",),
    "G53": ("intervention_sensitivity",),
}

STAGE_ACCEPTANCE = {
    "G35": "typed operation graph validates, budgets and executes a trusted pure operation",
    "G36": "core inference operations register under typed contracts",
    "G37": "controller records a durable, replay-safe cognitive episode",
    "G38": "working memory updates by revision and persists task state",
    "G39": "consolidation evaluates repeated evidence without bypassing promotion rules",
    "G40": "planner selects a feasible low-cost plan and rejects disallowed effects",
    "G41": "concept dimensions survive held-out transfer",
    "G42": "relational concepts align across structurally equivalent domains",
    "G43": "projected rules pass positive and negative target-domain cases",
    "G44": "compositional concepts pass held-out evaluation",
    "G45": "candidate representations are constructed and evaluated",
    "G46": "representation selection uses validation before sealed final test",
    "G47": "experience events become validated structural representations",
    "G48": "label-blind temporal motifs transfer to held-out episodes",
    "G49": "temporal role patterns remain invariant under symbol renaming",
    "G50": "compositional event structures preserve actor/action roles and order",
    "G51": "nonlocal event dependencies survive validation and final-test transfer",
    "G52": "competing explanations retain counterevidence and reject weaker accounts",
    "G53": "intervention-paired sensitivity passes held-out randomized comparisons",
}


def _plain(value: Any):
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {k: _plain(v) for k, v in asdict(value).items()}
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list, set, frozenset)):
        return [_plain(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return repr(value)


def _episode(name, label, rows):
    from .experience_representation import ExperienceEpisode, ExperienceEvent
    return ExperienceEpisode(name, label, tuple(
        ExperienceEvent(name + ":e" + str(i), i, actor, action)
        for i, (actor, action) in enumerate(rows)
    ))


def _event_partitions():
    train = (
        _episode("g53-tr1", True, (("a","start"),("b","middle"),("a","finish"))),
        _episode("g53-tr2", True, (("x","begin"),("y","other"),("x","end"))),
        _episode("g53-tr3", False, (("a","start"),("b","middle"),("c","finish"))),
        _episode("g53-tr4", False, (("x","begin"),("y","other"),("z","end"))),
        _episode("g53-tr5", True, (("m","open"),("n","wait"),("m","close"))),
        _episode("g53-tr6", False, (("m","open"),("n","wait"),("p","close"))),
    )
    validation = (
        _episode("g53-va1", True, (("r","enter"),("s","pause"),("r","exit"))),
        _episode("g53-va2", False, (("r","enter"),("s","pause"),("t","exit"))),
        _episode("g53-va3", True, (("q","begin"),("w","wait"),("q","end"))),
        _episode("g53-va4", False, (("q","begin"),("w","wait"),("e","end"))),
    )
    test = (
        _episode("g53-te1", True, (("u","enter"),("v","pause"),("u","exit"))),
        _episode("g53-te2", False, (("u","enter"),("v","pause"),("z","exit"))),
        _episode("g53-te3", True, (("j","begin"),("k","wait"),("j","end"))),
        _episode("g53-te4", False, (("j","begin"),("k","wait"),("l","end"))),
    )
    return train, validation, test


def _concept_rows():
    from .concept_discovery import ConceptObservation
    train = (
        ConceptObservation("c-tr1", True, {"habitat":"water","size":2,"active":True}),
        ConceptObservation("c-tr2", True, {"habitat":"water","size":3,"active":True}),
        ConceptObservation("c-tr3", False, {"habitat":"land","size":2,"active":False}),
        ConceptObservation("c-tr4", False, {"habitat":"land","size":4,"active":False}),
        ConceptObservation("c-tr5", True, {"habitat":"water","size":5,"active":True}),
        ConceptObservation("c-tr6", False, {"habitat":"land","size":1,"active":False}),
    )
    validation = (
        ConceptObservation("c-va1", True, {"habitat":"water","size":8,"active":True}),
        ConceptObservation("c-va2", False, {"habitat":"land","size":8,"active":False}),
    )
    test = (
        ConceptObservation("c-te1", True, {"habitat":"water","size":9,"active":True}),
        ConceptObservation("c-te2", False, {"habitat":"land","size":9,"active":False}),
    )
    return train, validation, test


def _make_rule(rule_id, head, body, types, context):
    from .reasoning import Rule
    variables = {name: Term(name, kind=TermKind.VARIABLE, type_name=types[i])
                 for i, name in enumerate(("X","Y","Z"))}
    return Rule(rule_id, Atom(head,(variables["X"],variables["Z"]),context),
        tuple(Atom(name,tuple(variables[v] for v in args),context) for name,args in body))


def _run_g35():
    from .g35_operation_runtime import (CognitiveValue, OperationGraph, OperationNode,
        OperationRegistry, OperationSpec, ExecutionStatus, execute_graph)
    registry=OperationRegistry()
    registry.register(OperationSpec("identity-int","1","curriculum",{"x":"integer"},"integer",estimated_steps=1),
        lambda values,budget: CognitiveValue("integer",values["x"].data))
    result=execute_graph(OperationGraph("g35-curriculum",(
        OperationNode("result","identity-int",{"x":CognitiveValue("integer",7)}),)),registry,
        budget=ResourceBudget(max_steps=10))
    return result.status is ExecutionStatus.COMPLETE, result


def _run_g36():
    from .operation_catalog import build_core_operation_registry
    registry=build_core_operation_registry()
    required={
        "g1.forward_chain": ({"request":"inference_request"},"inference_summary"),
        "g2.semi_naive": ({"request":"inference_request"},"inference_summary"),
    }
    checks={}
    for operation_id,(inputs,output) in required.items():
        entry=registry.get(operation_id)
        if entry is None:
            checks[operation_id]={"registered":False}
            continue
        spec,handler=entry
        checks[operation_id]={
            "registered":True,
            "typed_inputs":dict(spec.input_kinds)==inputs,
            "typed_output":spec.output_kind==output,
            "trusted_handler":callable(handler),
            "pure_effect":spec.effect.value=="pure",
        }
    passed=(set(registry._entries)==set(required)
        and all(all(value for key,value in row.items() if key!="registered")
                and row["registered"] for row in checks.values()))
    return passed,{"registered_operations":sorted(registry._entries),"contract_checks":checks}


def _run_g37(store):
    from .cognitive_controller import CognitiveController,ControlStatus
    from .operation_catalog import build_core_operation_registry
    from .language_frontend import parse_controlled_utterance
    parsed=parse_controlled_utterance("water contains hydrogen")
    controller=CognitiveController(store,build_core_operation_registry())
    first=controller.run("g37-bootstrap-episode",parsed.intent,graph=None,
        budget=ResourceBudget(max_steps=100))
    durable=(first.memory_record_id is not None
        and store.get(first.memory_record_id) is not None)
    replay=controller.run("g37-bootstrap-episode",parsed.intent,graph=None,
        budget=ResourceBudget(max_steps=100))
    passed=(durable and replay.status is ControlStatus.REPLAYED
        and replay.memory_record_id==first.memory_record_id)
    return passed,{"first_status":first.status.value,"replay_status":replay.status.value,
        "memory_record_id":first.memory_record_id,"durable_record_verified":durable}


def _run_g38(store):
    from .cognitive_workspace import CognitiveWorkspace
    workspace=CognitiveWorkspace(store)
    task_id="g38-developmental-workspace"
    current=workspace.current(task_id)
    if current is not None and current.status=="closed":
        reopened=CognitiveWorkspace(PersistentCognitiveStore(store.path)).current(task_id)
        passed=(reopened is not None and reopened.status=="closed"
            and reopened.revision==current.revision and reopened.open_questions==())
        return passed,{"closed_revision":current.revision,
            "reopened_revision":reopened.revision if reopened else None,
            "persisted_after_reopen":passed}
    if current is None:
        current=workspace.create(task_id,"Build and validate a shared cognitive workspace")
    updated=workspace.update(task_id,expected_revision=current.revision,
        open_questions=("Which assumptions still require evidence?",))
    updated=workspace.update(task_id,expected_revision=updated.revision,open_questions=())
    closed=workspace.close(task_id,expected_revision=updated.revision)
    reopened=CognitiveWorkspace(PersistentCognitiveStore(store.path)).current(task_id)
    passed=(closed.status=="closed" and reopened is not None
        and reopened.status=="closed" and reopened.revision==closed.revision
        and reopened.open_questions==())
    return passed,{"closed_revision":closed.revision,
        "reopened_revision":reopened.revision if reopened else None,
        "persisted_after_reopen":passed}


def _run_g39(store):
    from .memory_consolidation import ConsolidationStatus,MemoryConsolidator
    # Seed three independent, structurally identical successful episodes. This
    # exercises the real evidence threshold and durable proposal path rather
    # than treating an empty consolidation pass as a successful stage.
    def episode(task_id,output_kind="integer"):
        node_id="node-"+task_id
        payload={
            "task_id":task_id,"task_family":"g39_consolidation_acceptance",
            "status":"executed",
            "graph":{"nodes":[{"node_id":node_id,"operation_id":"g39.identity",
                "inputs":{"value":{"kind":"integer","data_digest":"input-"+task_id}}}]},
            "execution":{"trace":[{"status":"complete","node_id":node_id,
                "operation_id":"g39.identity","operation_version":"1"}],
                "outputs":{node_id:{"kind":output_kind,"data_digest":"output-"+task_id}}}
        }
        return CognitiveRecord("episode:"+task_id,"cognitive_episode",payload,
            Provenance("g39-acceptance","synthetic_stage_episode","1",task_id))
    for task_id in ("g39-independent-a","g39-independent-b","g39-independent-c"):
        record=episode(task_id)
        if store.get(record.record_id) is None:
            store.add(record)
    consolidator=MemoryConsolidator(store,min_independent_episodes=3)
    first=consolidator.consolidate(task_family="g39_consolidation_acceptance")
    initial=next((row for row in first
        if row.status in (ConsolidationStatus.PROPOSED,ConsolidationStatus.DISPUTED)),None)
    if initial is None or initial.record_id is None:
        return False,{"phase":"independent_evidence","results":_plain(first),
            "reason":"three independent matching episodes did not produce a consolidation record"}
    proposal=store.get(initial.record_id)
    if (proposal is None or proposal.payload.get("status")!=ConsolidationStatus.PROPOSED.value
            or proposal.payload.get("promotion")!="not_authorized"
            or proposal.payload.get("execution")!="not_authorized"):
        return False,{"phase":"promotion_safety",
            "reason":"the original three-episode proposal was missing or over-authorized"}
    # A fourth structurally identical but outcome-conflicting episode must
    # change the review state to disputed, never execute or silently promote.
    conflict=episode("g39-independent-conflict","text")
    if store.get(conflict.record_id) is None:
        store.add(conflict)
    second=consolidator.consolidate(task_family="g39_consolidation_acceptance")
    disputed=next((row for row in second
        if row.pattern_digest==initial.pattern_digest),None)
    reviews=[row for row in store.records()
        if row.kind=="consolidation_review"
        and row.payload.get("pattern_digest")==initial.pattern_digest
        and row.payload.get("status")==ConsolidationStatus.DISPUTED.value]
    disputed_record=reviews[-1] if reviews else None
    passed=(disputed is not None and disputed.status is ConsolidationStatus.DISPUTED
        and disputed_record is not None
        and disputed_record.payload.get("promotion")=="not_authorized"
        and disputed_record.payload.get("execution")=="not_authorized")
    return passed,{"independent_successes":len(proposal.payload.get("supporting_episode_ids",())),
        "initial_proposal_status":proposal.payload.get("status"),
        "conflict_status":disputed.status.value if disputed else "missing",
        "proposal_promotion":proposal.payload.get("promotion"),
        "conflict_promotion":disputed_record.payload.get("promotion") if disputed_record else None,
        "conflict_execution":disputed_record.payload.get("execution") if disputed_record else None}


def _run_g40(store):
    from .adaptive_planning import AdaptivePlanner, PlanCandidate
    from .g35_operation_runtime import (CognitiveValue,OperationGraph,OperationNode,
        OperationRegistry,OperationSpec)
    registry=OperationRegistry()
    registry.register(OperationSpec("g40-fast","1","planning",{"x":"integer"},"integer",estimated_steps=1),
        lambda values,budget:CognitiveValue("integer",values["x"].data+1))
    registry.register(OperationSpec("g40-slow","1","planning",{"x":"integer"},"integer",estimated_steps=8),
        lambda values,budget:CognitiveValue("integer",values["x"].data+1))
    def candidate(pid,op):
        return PlanCandidate(pid,OperationGraph(pid,(OperationNode("out",op,{"x":CognitiveValue("integer",2)}),)))
    decision=AdaptivePlanner(registry,store=store).select((candidate("slow","g40-slow"),candidate("fast","g40-fast")),
        budget=ResourceBudget(max_steps=20),target_output_kind="integer")
    return decision.selected is not None and decision.selected.plan_id=="fast", decision


def _run_g41():
    from .concept_discovery import discover_concept_dimensions
    train,valid,_=_concept_rows()
    result=discover_concept_dimensions(train,valid,budget=ResourceBudget(max_steps=10000))
    return result.complete and bool(result.hypotheses), result


def _run_g42():
    from .concept_alignment import discover_shared_relational_concept
    a=_make_rule("people-rule","can_access_lab",
        (("member_of",("X","Y")),("assigned_to",("Y","Z"))),
        ("person","team","facility"),"people")
    b=_make_rule("network-rule","device_reaches_service",
        (("connected_to",("X","Y")),("routes_to",("Y","Z"))),
        ("device","router","service"),"network")
    result=discover_shared_relational_concept((("people",a),("network",b)),
        budget=ResourceBudget(max_candidates=10000))
    return result.complete and result.discovered, result


def _run_g43():
    from .analogical_transfer import TransferExample,validate_analogical_transfer
    from .concept_alignment import discover_shared_relational_concept
    source=_make_rule("people-rule","can_access_lab",
        (("member_of",("X","Y")),("assigned_to",("Y","Z"))),
        ("person","team","facility"),"people")
    target=_make_rule("network-rule","device_reaches_service",
        (("connected_to",("X","Y")),("routes_to",("Y","Z"))),
        ("device","router","service"),"network")
    alignment=discover_shared_relational_concept((("people",source),("network",target)))
    def fact(pred,left,right,left_type,right_type):
        return Atom(pred,(Term(left,type_name=left_type),Term(right,type_name=right_type)),"network")
    examples=(
        TransferExample("g43-positive",(fact("connected_to","d1","r1","device","router"),
            fact("routes_to","r1","s1","router","service")),True),
        TransferExample("g43-negative",(fact("connected_to","d2","r2","device","router"),
            fact("routes_to","r3","s2","router","service")),False),
    )
    result=validate_analogical_transfer(alignment,source,source_domain_id="people",
        target_domain_id="network",target_context="network",examples=examples,
        budget=ResourceBudget(max_steps=10000))
    return result.complete and result.validated, result


def _run_g44():
    from .compositional_concepts import discover_compositional_concepts
    train,valid,_=_concept_rows()
    result=discover_compositional_concepts(train,valid,max_terms=2,
        budget=ResourceBudget(max_candidates=10000))
    return result.complete and bool(result.hypotheses), result


def _run_g45_g46():
    from .representation_construction import construct_and_evaluate_representations
    from .representation_evaluation import evaluate_representation_with_sealed_test
    from .concept_discovery import ConceptObservation
    train=(
        ConceptObservation("r-tr1",True,{"left":"red","right":"red"}),
        ConceptObservation("r-tr2",True,{"left":"blue","right":"blue"}),
        ConceptObservation("r-tr3",False,{"left":"red","right":"blue"}),
        ConceptObservation("r-tr4",False,{"left":"blue","right":"red"}),
    )
    valid=(
        ConceptObservation("r-va1",True,{"left":"green","right":"green"}),
        ConceptObservation("r-va2",False,{"left":"green","right":"yellow"}),
    )
    test=(
        ConceptObservation("r-te1",True,{"left":"black","right":"black"}),
        ConceptObservation("r-te2",False,{"left":"black","right":"white"}),
    )
    built=construct_and_evaluate_representations(train,valid,budget=ResourceBudget(max_candidates=10000))
    sealed=evaluate_representation_with_sealed_test(train,valid,test,budget=ResourceBudget(max_candidates=10000))
    return (built.complete and built.selected is not None,
            sealed.complete and sealed.representation_id is not None), (built,sealed)


def _run_g47_g50():
    from .experience_representation import construct_experience_representations
    from .temporal_motifs import discover_temporal_motifs
    from .temporal_role_patterns import discover_temporal_role_patterns
    from .event_structure_discovery import discover_compositional_event_structures
    budget=lambda:ResourceBudget(max_steps=100000,max_candidates=100000)
    # G47: repeated-action experience features transfer to renamed action symbols.
    g47_train=(
        _episode("g47-tr1",True,(("a","open"),("b","move"),("a","open"))),
        _episode("g47-tr2",True,(("x","turn"),("y","wait"),("x","turn"))),
        _episode("g47-tr3",False,(("a","open"),("b","move"),("c","close"))),
        _episode("g47-tr4",False,(("x","turn"),("y","wait"),("z","leave"))),
    )
    g47_valid=(
        _episode("g47-va1",True,(("m","lift"),("n","carry"),("m","lift"))),
        _episode("g47-va2",False,(("m","lift"),("n","carry"),("p","drop"))),
    )
    g47_test=(
        _episode("g47-te1",True,(("r","push"),("s","roll"),("r","push"))),
        _episode("g47-te2",False,(("r","push"),("s","roll"),("t","stop"))),
    )
    # G48: mine action motifs only on training; preserve the discriminating
    # execute/verify versus execute/abandon motif across renamed contexts.
    g48_train=(
        _episode("g48-tr1",True,(("a","prepare"),("b","execute"),("c","verify"),("d","finish"))),
        _episode("g48-tr2",True,(("x","start"),("y","execute"),("z","verify"),("w","close"))),
        _episode("g48-tr3",False,(("a","prepare"),("b","execute"),("c","abandon"),("d","stop"))),
        _episode("g48-tr4",False,(("x","start"),("y","execute"),("z","abandon"),("w","stop"))),
    )
    g48_valid=(
        _episode("g48-va1",True,(("m","begin"),("n","execute"),("o","verify"),("p","close"))),
        _episode("g48-va2",False,(("m","begin"),("n","execute"),("o","abandon"),("p","close"))),
    )
    g48_test=(
        _episode("g48-te1",True,(("r","enter"),("s","execute"),("t","verify"),("u","exit"))),
        _episode("g48-te2",False,(("r","enter"),("s","execute"),("t","abandon"),("u","exit"))),
    )
    # G49: repeated action-role structure must survive renaming.
    g49_train=(
        _episode("g49-tr1",True,(("a","prepare"),("b","execute"),("c","prepare"),("d","finish"))),
        _episode("g49-tr2",True,(("x","start"),("y","verify"),("z","start"),("w","close"))),
        _episode("g49-tr3",False,(("a","prepare"),("b","execute"),("c","abandon"),("d","stop"))),
        _episode("g49-tr4",False,(("x","start"),("y","verify"),("z","abandon"),("w","stop"))),
    )
    g49_valid=(
        _episode("g49-va1",True,(("m","lift"),("n","carry"),("o","lift"),("p","leave"))),
        _episode("g49-va2",False,(("m","lift"),("n","carry"),("o","drop"),("p","leave"))),
    )
    g49_test=(
        _episode("g49-te1",True,(("r","push"),("s","roll"),("t","push"),("u","exit"))),
        _episode("g49-te2",False,(("r","push"),("s","roll"),("t","halt"),("u","exit"))),
    )
    # G50: preserve joint actor/action roles and event order.
    g50_train=(
        _episode("g50-tr1",True,(("a","prepare"),("b","act"),("a","verify"))),
        _episode("g50-tr2",True,(("x","begin"),("y","move"),("x","check"))),
        _episode("g50-tr3",False,(("a","prepare"),("b","act"),("c","abandon"))),
        _episode("g50-tr4",False,(("x","begin"),("y","move"),("z","stop"))),
    )
    g50_valid=(
        _episode("g50-va1",True,(("m","open"),("n","work"),("m","confirm"))),
        _episode("g50-va2",False,(("m","open"),("n","work"),("p","quit"))),
    )
    g50_test=(
        _episode("g50-te1",True,(("r","enter"),("s","process"),("r","approve"))),
        _episode("g50-te2",False,(("r","enter"),("s","process"),("t","cancel"))),
    )
    return (
        construct_experience_representations(g47_train,g47_valid,g47_test,budget=budget()),
        discover_temporal_motifs(g48_train,g48_valid,g48_test,budget=budget()),
        discover_temporal_role_patterns(g49_train,g49_valid,g49_test,budget=budget()),
        discover_compositional_event_structures(g50_train,g50_valid,g50_test,budget=budget()),
    )

def _run_g51_g52_g53():
    from .nonlocal_event_dependencies import discover_nonlocal_event_dependencies
    from .competing_explanations import compare_competing_explanations
    from .intervention_sensitivity import InterventionPair,evaluate_intervention_sensitivity
    train,valid,test=_event_partitions()
    g51=discover_nonlocal_event_dependencies(train,valid,test,budget=ResourceBudget(max_steps=100000))
    g52=compare_competing_explanations(train,valid,test,budget=ResourceBudget(max_steps=100000))
    def pair(name,changed):
        control=_episode(name+"-control",False,(("a","start"),("b","middle"),("c","end")))
        treated=_episode(name+"-treated",changed,(("x","start"),("y","middle"),("x" if changed else "z","end")))
        return InterventionPair(name,"treatment-A",control,treated,True)
    tr=tuple(pair("g53-tr"+str(i),i%2==0) for i in range(8))
    va=tuple(pair("g53-va"+str(i),i%2==0) for i in range(4))
    te=tuple(pair("g53-te"+str(i),i%2==0) for i in range(4))
    g53=evaluate_intervention_sensitivity(tr,va,te,budget=ResourceBudget(max_steps=100000))
    return g51,g52,g53


def _user_event_curricula(store: PersistentCognitiveStore):
    """Recover group-disjoint user event partitions from validated observations."""
    from .experience_representation import ExperienceEpisode,ExperienceEvent
    grouped={}
    rejected=[]
    for record in store.records():
        if record.kind!="experience_episode":
            continue
        payload=record.payload
        key=(str(payload.get("dataset_id","")),str(payload.get("task_id","")))
        partition=str(payload.get("partition",""))
        if not all(key) or partition not in ("training","validation","final_test"):
            rejected.append(record.record_id+":invalid_identity_or_partition")
            continue
        try:
            events=tuple(ExperienceEvent(str(row["event_id"]),float(row["occurred_at"]),
                str(row["actor"]),str(row["action"])) for row in payload["events"])
            episode=ExperienceEpisode(str(payload["episode_id"]),payload["label"],events)
            grouped.setdefault(key,{"training":[],"validation":[],"final_test":[]})[partition].append(episode)
        except Exception as exc:
            rejected.append(record.record_id+":"+type(exc).__name__+":"+str(exc))
    valid=[]
    for key,parts in sorted(grouped.items()):
        if not all(parts[name] for name in ("training","validation","final_test")):
            rejected.append(str(key)+":missing_partition")
            continue
        if any(not any(x.label for x in parts[name]) or not any(not x.label for x in parts[name])
               for name in ("training","validation","final_test")):
            rejected.append(str(key)+":each_partition_requires_positive_and_negative_labels")
            continue
        ids=[x.episode_id for name in ("training","validation","final_test") for x in parts[name]]
        if len(ids)!=len(set(ids)):
            rejected.append(str(key)+":episode_id_overlap")
            continue
        valid.append((key,tuple(parts["training"]),tuple(parts["validation"]),tuple(parts["final_test"])))
    return valid,rejected


def _run_user_event_curriculum(store: PersistentCognitiveStore):
    from .experience_representation import construct_experience_representations
    from .temporal_motifs import discover_temporal_motifs
    from .temporal_role_patterns import discover_temporal_role_patterns
    from .event_structure_discovery import discover_compositional_event_structures
    from .nonlocal_event_dependencies import discover_nonlocal_event_dependencies
    from .competing_explanations import compare_competing_explanations
    curricula,rejected=_user_event_curricula(store)
    rows=[]
    for (dataset_id,task_id),train,valid,test in curricula:
        budget=lambda:ResourceBudget(max_steps=200000,max_candidates=200000,max_records=50000)
        calls={
            "G47":lambda:construct_experience_representations(train,valid,test,budget=budget()),
            "G48":lambda:discover_temporal_motifs(train,valid,test,budget=budget()),
            "G49":lambda:discover_temporal_role_patterns(train,valid,test,budget=budget()),
            "G50":lambda:discover_compositional_event_structures(train,valid,test,budget=budget()),
            "G51":lambda:discover_nonlocal_event_dependencies(train,valid,test,budget=budget()),
            "G52":lambda:compare_competing_explanations(train,valid,test,budget=budget()),
        }
        results={}
        for stage,call in calls.items():
            try: results[stage]=call()
            except Exception as exc: results[stage]={"error":type(exc).__name__,"detail":str(exc)}
        statuses={stage:("passed" if getattr(result,"complete",False)
            and getattr(result,"evaluation",None) is not None else "incomplete")
            for stage,result in results.items()}
        summary={stage:{"status":statuses[stage],"digest":stable_digest(_plain(result))}
                 for stage,result in results.items()}
        payload={"dataset_id":dataset_id,"task_id":task_id,"stages":summary,
            "G53":"not_applicable_no_randomized_intervention_pairs",
            "training_episodes":len(train),"validation_episodes":len(valid),
            "final_test_episodes":len(test),"promotion":"provisional_only"}
        rid="dataset-developmental-curriculum:"+stable_digest((dataset_id,task_id))
        provenance=Provenance(dataset_id,"user_event_episode_curriculum","1",task_id)
        if store.get(rid) is None:
            store.add(CognitiveRecord(rid,"dataset_developmental_stage_result",payload,provenance))
        rows.append(payload)
    return rows,rejected


def _run_user_intervention_curriculum(store: PersistentCognitiveStore):
    from .experience_representation import ExperienceEpisode,ExperienceEvent
    from .intervention_sensitivity import InterventionPair,evaluate_intervention_sensitivity
    grouped={}; rejected=[]
    for record in store.records():
        if record.kind!="intervention_pair_observation": continue
        p=record.payload
        key=(str(p.get("dataset_id","")),str(p.get("task_id","")))
        partition=str(p.get("partition",""))
        if not all(key) or partition not in ("training","validation","final_test"):
            rejected.append(record.record_id+":invalid_identity_or_partition"); continue
        try:
            arms={}
            for arm in ("control","treated"):
                row=p[arm]
                events_list=[]
                for event in row["events"]:
                    timestamp=event["occurred_at"]
                    if (isinstance(timestamp,bool) or not isinstance(timestamp,(int,float))
                            or int(timestamp)!=timestamp):
                        raise ValueError("intervention event timestamp must be an integer")
                    events_list.append(ExperienceEvent(str(event["event_id"]),int(timestamp),
                        str(event["actor"]),str(event["action"])))
                events=tuple(events_list)
                arms[arm]=ExperienceEpisode(str(row["episode_id"]),row["label"],events)
            pair=InterventionPair(str(p["pair_id"]),str(p["intervention_id"]),
                arms["control"],arms["treated"],p["randomized"])
            grouped.setdefault(key,{"training":[],"validation":[],"final_test":[]})[partition].append(pair)
        except Exception as exc:
            rejected.append(record.record_id+":"+type(exc).__name__+":"+str(exc))
    rows=[]
    for key,parts in sorted(grouped.items()):
        if not all(parts[name] for name in ("training","validation","final_test")):
            rejected.append(str(key)+":missing_intervention_partition"); continue
        if any(not any(pair.treated.label for pair in parts[name])
               or not any(not pair.treated.label for pair in parts[name])
               for name in ("training","validation","final_test")):
            rejected.append(str(key)+":each_intervention_partition_requires_positive_and_negative_outcomes")
            continue
        try:
            result=evaluate_intervention_sensitivity(tuple(parts["training"]),
                tuple(parts["validation"]),tuple(parts["final_test"]),
                budget=ResourceBudget(max_steps=200000,max_candidates=200000,max_records=50000))
            status="passed" if result.complete and result.evaluation is not None else "incomplete"
            payload={"dataset_id":key[0],"task_id":key[1],"status":status,
                "result":_plain(result),"result_digest":stable_digest(_plain(result)),
                "pairs_training":len(parts["training"]),"pairs_validation":len(parts["validation"]),
                "pairs_final_test":len(parts["final_test"]),"promotion":"provisional_only"}
            rid="dataset-intervention-curriculum:"+stable_digest(key)
            if store.get(rid) is None:
                store.add(CognitiveRecord(rid,"dataset_intervention_stage_result",payload,
                    Provenance(key[0],"user_randomized_intervention_curriculum","1",key[1])))
            rows.append(payload)
        except Exception as exc:
            rows.append({"dataset_id":key[0],"task_id":key[1],"status":"incomplete",
                "error":type(exc).__name__,"detail":str(exc)})
    return rows,rejected


def run_g35_g53(store: PersistentCognitiveStore, *, state_dir=None) -> dict:
    """Execute ordered developmental work and persist each stage outcome."""
    results={}
    passed_stages=set()
    stage_digests={}
    for record in store.records():
        if record.kind in ("developmental_stage_result","developmental_stage_revision"):
            payload=record.payload
            if payload.get("curriculum_revision")==STAGE_REVISION and payload.get("status")=="passed":
                passed_stages.add(payload.get("stage"))
                stage_digests[payload.get("stage")]=payload.get("result_digest","reused")
    def commit(stage,passed,result):
        summary=_plain(result)
        payload={"stage":stage,"curriculum_revision":STAGE_REVISION,
                 "status":"passed" if passed else "incomplete",
                 "acceptance":STAGE_ACCEPTANCE[stage],"result":summary,
                 "result_digest":stable_digest(summary),"promotion":"provisional_only"}
        rid="developmental-stage:"+stage
        prior=store.get(rid)
        record=CognitiveRecord(rid,"developmental_stage_result",payload,
            Provenance("gaifia-g35-g53-curriculum","synthetic_stage_curriculum","1",stage))
        if prior is None: store.add(record)
        elif prior.payload.get("result_digest")!=payload["result_digest"]:
            store.add(CognitiveRecord(rid+":"+payload["result_digest"][:12],
                "developmental_stage_revision",payload,record.provenance))
        results[stage]={"status":payload["status"],"digest":payload["result_digest"]}
        if passed:
            passed_stages.add(stage)
            stage_digests[stage]=payload["result_digest"]
    def already_passed(stage):
        if stage in passed_stages:
            results[stage]={"status":"passed","digest":stage_digests.get(stage,"reused"),
                "reused_checkpoint":True}
            return True
        return False

    simple=[
        ("G35",lambda:_run_g35()),
        ("G36",lambda:_run_g36()),
        ("G37",lambda:_run_g37(store)),
        ("G38",lambda:_run_g38(store)),
        ("G39",lambda:_run_g39(store)),
        ("G40",lambda:_run_g40(store)),
        ("G41",lambda:_run_g41()),
        ("G42",lambda:_run_g42()),
        ("G43",lambda:_run_g43()),
        ("G44",lambda:_run_g44()),
    ]
    for stage,fn in simple:
        if already_passed(stage): continue
        try:
            passed,result=fn()
            commit(stage,bool(passed),result)
        except Exception as exc:
            commit(stage,False,{"error":type(exc).__name__,"detail":str(exc)})
    if not (already_passed("G45") and already_passed("G46")):
        try:
            (g45,g46),results_45_46=_run_g45_g46()
            commit("G45",g45,results_45_46[0]); commit("G46",g46,results_45_46[1])
        except Exception as exc:
            commit("G45",False,{"error":type(exc).__name__,"detail":str(exc)})
            commit("G46",False,{"error":type(exc).__name__,"detail":str(exc)})
    if not all(already_passed(stage) for stage in ("G47","G48","G49","G50")):
        try:
            r47,r48,r49,r50=_run_g47_g50()
            commit("G47",r47.complete and r47.evaluation is not None,r47)
            commit("G48",r48.complete and r48.evaluation is not None,r48)
            commit("G49",r49.complete and r49.evaluation is not None,r49)
            commit("G50",r50.complete and r50.evaluation is not None,r50)
        except Exception as exc:
            for stage in ("G47","G48","G49","G50"):
                commit(stage,False,{"error":type(exc).__name__,"detail":str(exc)})
    if not all(already_passed(stage) for stage in ("G51","G52","G53")):
        try:
            r51,r52,r53=_run_g51_g52_g53()
            commit("G51",r51.complete and r51.evaluation is not None,r51)
            commit("G52",r52.complete and r52.evaluation is not None,r52)
            commit("G53",r53.complete and r53.evaluation is not None,r53)
        except Exception as exc:
            for stage in ("G51","G52","G53"):
                commit(stage,False,{"error":type(exc).__name__,"detail":str(exc)})
    user_event_results,user_event_rejections=_run_user_event_curriculum(store)
    user_intervention_results,user_intervention_rejections=_run_user_intervention_curriculum(store)
    passed=all(row["status"]=="passed" for row in results.values()) and len(results)==19
    report={"schema":2,"target":"G35-G53","stage_count":len(results),
        "passed_count":sum(1 for row in results.values() if row["status"]=="passed"),
        "all_stages_passed":passed,"stages":results,
        "user_event_curricula":user_event_results,
        "user_event_rejections":user_event_rejections,
        "user_intervention_curricula":user_intervention_results,
        "user_intervention_rejections":user_intervention_rejections,
        "execution":"android_local_only",
        "training_data":"bounded CC0 synthetic developmental episodes plus validated user event partitions"}
    if state_dir:
        path=__import__("pathlib").Path(state_dir)/"developmental-curriculum-g35-g53.json"
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_suffix(".tmp")
        temp.write_text(json.dumps(report,sort_keys=True,indent=2),encoding="utf-8")
        temp.replace(path)
    return report
