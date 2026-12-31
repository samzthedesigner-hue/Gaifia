"""Phone-side autonomous coordinator for proposal-only specialist execution.

Workers share one read-only task context and one resource budget. Only this
coordinator validates proposals and commits durable records to the shared
cognitive store. Imported source is always treated as data.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any, Mapping

from .core import Atom, CognitiveRecord, Provenance, ResourceBudget, Term, TermKind, stable_digest
from .reasoning import infer
from .g25_curriculum import DOMAINS, fingerprint_text
from .language_frontend import parse_controlled_utterance, ParseStatus
from .language_learning import parse_with_learned_constructions
from .lexical_learning import lexical_profile
from .programming_analysis import analyze_python_source
from .persistent_store import PersistentCognitiveStore
from .dacs import DemandActivatedSubsystems
from .cognitive_controller import CognitiveController, ControlStatus
from .adaptive_planning import AdaptivePlanner, PlanCandidate
from .memory_consolidation import MemoryConsolidator
from .operation_catalog import build_core_operation_registry
from .cognitive_workspace import CognitiveWorkspace, Intermediate
from .specialist_workers import (
    SequentialSpecialistCoordinator, SpecialistRegistry, TaskEnvelope, WorkerSpec,
)


def _dacs_summary(shared: Mapping[str, Any], content: str | None = None) -> dict:
    """Use the demand-loaded page as bounded, provenance-linked evidence context.

    Only identifiers, fingerprints and locators are exposed to workers; raw
    neighboring examples are not copied into proposals or durable memory.
    """
    resources=shared.get("__dacs_resources__",{})
    references=[]
    matching=[]
    target=fingerprint_text(content) if isinstance(content,str) and content.strip() else None
    for resource_id,page in sorted(resources.items()):
        if not isinstance(page,Mapping):
            continue
        for row in page.get("records",())[:64]:
            if not isinstance(row,Mapping):
                continue
            experience_id=str(row.get("experience_id",""))
            fingerprint=str(row.get("content_fingerprint",""))
            same=(target is not None and fingerprint==target)
            row_content=row.get("content")
            if target is not None and isinstance(row_content,str):
                same=same or fingerprint_text(row_content)==target
            reference={"resource_id":resource_id,"experience_id":experience_id,
                "content_fingerprint":fingerprint,"source_locator":str(row.get("source_locator","")),
                "same_observation":bool(same)}
            references.append(reference)
            if same and experience_id:
                matching.append(experience_id)
    return {"resource_ids":sorted(resources),
        "records_available":len(references),
        "record_references":references,
        "matching_record_ids":sorted(set(matching)),
        "pages":{key:{"cursor":value.get("cursor"),"next_cursor":value.get("next_cursor"),
            "complete":value.get("complete"),"sha256":value.get("sha256"),
            "version":value.get("version")} for key,value in resources.items()
            if isinstance(value,Mapping)}}


def _evidence_worker(task: TaskEnvelope, shared: Mapping[str, Any], budget: ResourceBudget):
    budget.consume_steps()
    content=str(shared["content"])
    return {
        "status":"proposed",
        "result":{"kind":"source_observation","payload":{
            "dataset_id":shared["dataset_id"],"domain":task.domain,
            "content_sha256":hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "source_locator":shared["source_locator"],
            "dacs_context":_dacs_summary(shared,content),
        }},
        "evidence_refs":list(task.context_refs),
        "assumptions":[],
        "unresolved":[],
        "proposed_changes":[],
    }


def _language_worker(task: TaskEnvelope, shared: Mapping[str, Any], budget: ResourceBudget):
    budget.consume_steps()
    learned=parse_with_learned_constructions(str(shared["content"]),shared["store"])
    if learned.get("status")=="parsed":
        meaning=learned["meaning"]
        return {"status":"proposed","result":{"kind":"language_observation","payload":{
            "construction":meaning["construction_id"],"speech_act":meaning["speech_act"],
            "subject":meaning["slots"]["subject"],"relation":meaning["slots"]["relation"],
            "object":meaning["slots"]["object"],"polarity":meaning["polarity"],
            "source_text":str(shared["content"]),"learner":"validated_learned_construction",
            "dacs_context":_dacs_summary(shared,str(shared["content"]))}},
            "evidence_refs":list(task.context_refs),"assumptions":[],"unresolved":[],"proposed_changes":[]}
    parsed=parse_controlled_utterance(str(shared["content"]))
    if parsed.status is not ParseStatus.PARSED or parsed.meaning is None:
        return {"status":"abstained","result":None,"evidence_refs":list(task.context_refs),
                "assumptions":[],"unresolved":[parsed.reason],"proposed_changes":[]}
    meaning=parsed.meaning
    return {
        "status":"proposed",
        "result":{"kind":"language_observation","payload":{
            "construction":meaning.construction,"speech_act":meaning.speech_act.value,
            "task_family":meaning.task_family.value,"subject":meaning.subject,
            "relation":meaning.relation,"object":meaning.object,
            "polarity":meaning.polarity,"source_text":str(shared["content"]),
            "dacs_context":_dacs_summary(shared,str(shared["content"])),
        }},
        "evidence_refs":list(task.context_refs),"assumptions":[],
        "unresolved":[],"proposed_changes":[],
    }


def _programming_worker(task: TaskEnvelope, shared: Mapping[str, Any], budget: ResourceBudget):
    budget.consume_steps()
    analysis=analyze_python_source(str(shared["content"]))
    return {
        "status":"proposed",
        "result":{"kind":"programming_structure_observation","payload":{
            "language":analysis.language,"source_sha256":analysis.source_sha256,
            "node_count":analysis.node_count,"function_count":analysis.function_count,
            "class_count":analysis.class_count,"call_count":analysis.call_count,
            "loop_count":analysis.loop_count,"conditional_count":analysis.conditional_count,
            "typed_relational_facts":list(analysis.facts),
            "dacs_context":_dacs_summary(shared,str(shared["content"])),
        }},
        "evidence_refs":list(task.context_refs),"assumptions":[],
        "unresolved":[],"proposed_changes":[],
    }


def _lexical_worker(task:TaskEnvelope,shared:Mapping[str,Any],budget:ResourceBudget):
    budget.consume_steps()
    profile=lexical_profile(str(shared['content']),shared['store'])
    if not profile['known_token_count']:
        return {'status':'abstained','result':None,'evidence_refs':list(task.context_refs),
            'assumptions':[],'unresolved':['no learned lexical evidence matched'],'proposed_changes':[]}
    return {'status':'proposed','result':{'kind':'lexical_observation','payload':{**profile,'dacs_context':_dacs_summary(shared,str(shared["content"]))}},
        'evidence_refs':list(task.context_refs),'assumptions':[],
        'unresolved':[],'proposed_changes':[]}

def _learning_worker(task: TaskEnvelope, shared: Mapping[str, Any], budget: ResourceBudget):
    """Route observations to registered curriculum adapters without claiming mastery."""
    budget.consume_steps()
    content=str(shared["content"])
    try:
        value=json.loads(content)
    except (TypeError,ValueError):
        value=None
    task_type="plain_text_corpus"
    if isinstance(value,Mapping):
        task_type=str(value.get("task_type","plain_text_corpus" if isinstance(value.get("text"),str) else ""))
    elif task.domain in ("programming","software_engineering","computer_science"):
        task_type="python_source"
    adapters={
        "arithmetic":"arithmetic_induction",
        "nary_integer_expression":"nary_induction",
        "relational_chain":"relational_learning",
        "relational_branching":"branching_relational_learning",
        "language_construction":"language_construction_learning",
        "procedure_trace":"validated_trace_induction",
        "representation_examples":"representation_learning",
        "proposition":"observed_fact_reasoning",
        "knowledge_fact":"observed_fact_reasoning",
        "python_source":"static_programming_analysis",
        "experience_episode":"G47_G52_event_curriculum",
        "event_episode":"G47_G52_event_curriculum",
        "intervention_pair":"G53_randomized_intervention_evaluation",
        "plain_text_corpus":"lexical_distribution_learning",
    }
    adapter=adapters.get(task_type)
    if adapter is None:
        return {"status":"abstained","result":None,"evidence_refs":list(task.context_refs),
            "assumptions":[],"unresolved":["no registered curriculum adapter for this observation type"],
            "proposed_changes":[]}
    return {"status":"proposed","result":{"kind":"learning_route","payload":{
        "dataset_id":shared["dataset_id"],"experience_id":shared.get("experience_id"),
        "domain":task.domain,"task_type":task_type,"adapter_id":adapter,
        "grouped_validation_required":True,"held_out_transfer_required":True,
        "promotion":"not_authorized_by_router","execution":"on_device_curriculum_only"}},
        "evidence_refs":list(task.context_refs),"assumptions":[],
        "unresolved":[],"proposed_changes":[]}


def _reasoning_worker(task: TaskEnvelope, shared: Mapping[str, Any], budget: ResourceBudget):
    """Run bounded P0 closure over previously observed, typed ground facts."""
    store=shared["store"]
    facts=[]
    polarity_index={}
    references=[]
    for record in store.records()[-1000:]:
        if record.kind!="proposition_observation":
            continue
        payload=record.payload
        if payload.get("domain") not in (task.domain,"global"):
            continue
        try:
            arguments=tuple(Term(str(value["name"]),TermKind(str(value.get("kind","constant"))),
                str(value.get("type_name","entity"))) for value in payload["arguments"])
            atom=Atom(str(payload["predicate"]),arguments,str(payload.get("context","default")))
            facts.append(atom)
            key=(atom.predicate,tuple((x.name,x.type_name) for x in atom.arguments),atom.context)
            polarity_index.setdefault(key,set()).add(bool(payload.get("polarity",True)))
            references.append(record.record_id)
        except Exception:
            continue
    result=infer(tuple(facts),(),budget)
    disputed=[stable_digest(key) for key,polarities in sorted(polarity_index.items(),key=lambda x:repr(x[0]))
        if polarities=={True,False}]
    return {"status":"proposed","result":{"kind":"reasoning_snapshot","payload":{
        "domain":task.domain,"observed_fact_count":len(facts),
        "unique_ground_fact_count":len(result.facts),"proof_count":len(result.proofs),
        "inference_complete":result.complete,"stop_reason":result.stop_reason,
        "disputed_belief_keys":disputed,"source_record_ids":references[:128],
        "rules_applied":0,"promotion":"observations_only_without_validated_rules"}},
        "evidence_refs":list(task.context_refs),"assumptions":[],
        "unresolved":[],"proposed_changes":[]}


def _memory_worker(task: TaskEnvelope, shared: Mapping[str, Any], budget: ResourceBudget):
    """Return bounded memory references; the worker never mutates durable state."""
    records=shared["store"].records()[-1000:]
    relevant=[]
    counts={}
    for record in records:
        payload=record.payload
        if payload.get("domain") not in (None,task.domain,"global") and payload.get("dataset_id")!=shared["dataset_id"]:
            continue
        budget.consume_steps()
        counts[record.kind]=counts.get(record.kind,0)+1
        relevant.append({"record_id":record.record_id,"kind":record.kind})
    return {"status":"proposed","result":{"kind":"memory_context","payload":{
        "domain":task.domain,"dataset_id":shared["dataset_id"],
        "relevant_record_count":len(relevant),"record_kind_counts":counts,
        "record_references":relevant[-128:],"durable_mutation":False}},
        "evidence_refs":list(task.context_refs),"assumptions":[],
        "unresolved":[],"proposed_changes":[]}


def _inquiry_worker(task: TaskEnvelope, shared: Mapping[str, Any], budget: ResourceBudget):
    budget.consume_steps()
    content=str(shared["content"])
    return {
        "status":"proposed",
        "result":{"kind":"inquiry_candidate","payload":{
            "domain":task.domain,"source_locator":shared["source_locator"],
            "question":"Which validated concept, relation or procedure does this observation support?",
            "trigger":"new_observation_requires_interpretation",
            "observation_digest":hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "dacs_context":_dacs_summary(shared,str(shared["content"])),
        }},
        "evidence_refs":list(task.context_refs),"assumptions":[],
        "unresolved":["question is a candidate and has not been answered"],
        "proposed_changes":[],
    }


def _critic_worker(task: TaskEnvelope, shared: Mapping[str, Any], budget: ResourceBudget):
    """Verify preceding worker proposals before the controller permits commits."""
    content=str(shared["content"])
    expected_digest=hashlib.sha256(content.encode("utf-8")).hexdigest()
    reviewed=[]
    skipped=[]
    rejected=[]
    has_source=False
    for proposal in shared.get("__prior_proposals__",()):
        budget.consume_steps()
        status=getattr(proposal,"status","failed")
        worker_id=str(getattr(proposal,"worker_id","unknown"))
        if getattr(proposal,"task_id",None)!=task.task_id:
            rejected.append(worker_id+":task_identity_mismatch")
            continue
        if status!="proposed":
            skipped.append({"worker":worker_id,"status":status})
            continue
        if tuple(getattr(proposal,"evidence_refs",()))!=tuple(task.context_refs):
            rejected.append(worker_id+":evidence_reference_mismatch")
            continue
        if getattr(proposal,"unresolved",()):
            if worker_id=="90-inquiry":
                skipped.append({"worker":worker_id,"status":"candidate_only"})
                continue
            rejected.append(worker_id+":unresolved_proposal")
            continue
        body=getattr(proposal,"result",None)
        if not isinstance(body,Mapping) or not isinstance(body.get("payload"),Mapping):
            rejected.append(worker_id+":unstructured_result")
            continue
        kind=str(body.get("kind",""))
        payload=body["payload"]
        if kind=="inquiry_candidate":
            if not str(payload.get("question","")).strip():
                rejected.append(worker_id+":empty_inquiry_candidate")
                continue
            skipped.append({"worker":worker_id,"status":"candidate_only"})
            continue
        if kind not in {"source_observation","language_observation",
                "programming_structure_observation","lexical_observation",
                "reasoning_snapshot","memory_context","learning_route"}:
            rejected.append(worker_id+":unsupported_proposal_kind")
            continue
        if kind=="source_observation":
            if payload.get("content_sha256")!=expected_digest:
                rejected.append(worker_id+":source_digest_mismatch")
                continue
            has_source=True
            context=payload.get("dacs_context",{})
            if isinstance(context,Mapping):
                for page in context.get("pages",{}).values():
                    if not page.get("sha256") or not page.get("version"):
                        rejected.append(worker_id+":dacs_page_provenance_missing")
                        break
        elif kind=="learning_route":
            approved={"arithmetic_induction","nary_induction","relational_learning",
                "branching_relational_learning","language_construction_learning",
                "validated_trace_induction","representation_learning","observed_fact_reasoning",
                "static_programming_analysis","G47_G52_event_curriculum",
                "G53_randomized_intervention_evaluation","lexical_distribution_learning"}
            if (payload.get("adapter_id") not in approved
                    or payload.get("promotion")!="not_authorized_by_router"
                    or payload.get("execution")!="on_device_curriculum_only"):
                rejected.append(worker_id+":unapproved_learning_route")
                continue
        elif kind=="language_observation":
            if payload.get("source_text")!=content:
                rejected.append(worker_id+":language_source_mismatch")
                continue
        elif kind=="programming_structure_observation":
            if payload.get("source_sha256")!=expected_digest or payload.get("execution_performed") is True:
                rejected.append(worker_id+":programming_source_or_execution_policy_mismatch")
                continue
        reviewed.append({"worker":worker_id,"kind":kind,"digest":getattr(proposal,"digest","")})
    verified=has_source and not rejected
    audit={"status":"verified" if verified else "rejected",
        "source_digest":expected_digest,"reviewed_proposals":reviewed,
        "skipped_optional_workers":skipped,"rejections":rejected,
        "source_observation_present":has_source,"commit_authority":"coordinator_only"}
    return {"status":"proposed","result":{"kind":"critic_audit","payload":audit},
        "evidence_refs":list(task.context_refs),"assumptions":[],
        "unresolved":[] if verified else list(rejected or ["source observation was not verified"]),
        "proposed_changes":[]}




class PhoneCognitiveCoordinator:
    """One shared-state coordinator with deterministic, demand-activated workers."""

    VERSION="2"

    def __init__(self, store: PersistentCognitiveStore):
        self.store=store
        self.operation_registry=build_core_operation_registry()
        self.controller=CognitiveController(store,self.operation_registry)
        self.planner=AdaptivePlanner(self.operation_registry,store=store)
        self.workspace=CognitiveWorkspace(store)
        self.consolidator=MemoryConsolidator(store,min_independent_episodes=3)
        self.dacs=DemandActivatedSubsystems(store.path.parent,
            warm_limit_bytes=8*1024*1024,hot_limit_bytes=2*1024*1024)
        self.cursor_path=store.path.parent/"dacs-cursors.json"
        try:
            cursor_state=json.loads(self.cursor_path.read_text(encoding="utf-8"))
        except (OSError,ValueError):
            cursor_state={}
        self.dacs_cursors={str(k):int(v) for k,v in cursor_state.get("cursors",{}).items()
            if isinstance(v,int) and not isinstance(v,bool) and v>=0}
        self.committed_tasks=set(cursor_state.get("committed_tasks",[]))
        self.registry=SpecialistRegistry()
        self.registry.register(WorkerSpec("00-evidence",DOMAINS,("capture_evidence",),_evidence_worker))
        self.registry.register(WorkerSpec("10-language",DOMAINS,("parse_language",),_language_worker))
        self.registry.register(WorkerSpec("20-programming",(
            "programming","software_engineering","computer_science","engineering",
            "mathematics","formal_sciences"),("analyze_source",),_programming_worker))
        self.registry.register(WorkerSpec("30-lexical",DOMAINS,("profile_lexicon",),_lexical_worker))
        self.registry.register(WorkerSpec("35-learning",DOMAINS,("route_learning",),_learning_worker))
        self.registry.register(WorkerSpec("40-reasoning",DOMAINS,("reason_over_observations",),_reasoning_worker))
        self.registry.register(WorkerSpec("50-memory",DOMAINS,("inspect_memory",),_memory_worker))
        self.registry.register(WorkerSpec("90-inquiry",DOMAINS,("generate_inquiry",),_inquiry_worker))
        self.registry.register(WorkerSpec("95-critic",DOMAINS,("audit_proposals",),_critic_worker))

    def execute_trusted_plan(self, *, task_id:str, resolution, candidates,
                             budget:ResourceBudget|None=None,
                             target_output_kind:str|None=None)->dict:
        """Run one explicit trusted plan through planner, controller and memory.

        Specialist workers never supply executable graphs. The host must provide
        typed PlanCandidate objects; the planner checks contracts, effects and
        resource costs before the controller executes the selected graph.
        """
        if not isinstance(task_id,str) or not task_id.strip():
            raise ValueError("cognitive task ID is required")
        rows=tuple(candidates)
        if any(not isinstance(row,PlanCandidate) for row in rows):
            raise ValueError("only typed trusted PlanCandidate objects may be planned")
        active_budget=budget or ResourceBudget()
        decision=self.planner.select(rows,budget=active_budget,
            target_output_kind=target_output_kind)
        selected=decision.selected
        graph=selected.graph if selected is not None else None
        control=self.controller.run(task_id,resolution,graph,budget=active_budget)
        outcome_record=None
        if control.execution is not None and selected is not None:
            outcome_record=self.planner.record_outcome(task_id=task_id,attempt=1,
                plan_id=selected.plan_id,result=control.execution)
        consolidation=()
        if control.status is ControlStatus.EXECUTED and resolution.frame is not None:
            family=resolution.frame.selected.task_family.value
            consolidation=self.consolidator.consolidate(task_family=family)
        workspace_id="phone-cognitive-task:"+task_id
        workspace=self.workspace.current(workspace_id)
        if workspace is None:
            goal=(resolution.frame.selected.desired_outcome
                  if resolution.frame is not None else "Resolve the supplied cognitive task")
            workspace=self.workspace.create(workspace_id,goal or "Resolve the supplied cognitive task")
        if workspace.status=="active":
            intermediate=Intermediate("plan-decision:"+task_id,"adaptive_plan_decision",{
                "planner_status":decision.status.value,
                "selected_plan_id":selected.plan_id if selected else None,
                "assessments":[{"plan_id":row.plan_id,"feasible":row.feasible,
                    "reason":row.reason,"cost":(None if row.cost is None else {"steps":row.cost.steps,"candidates":row.cost.candidates,"records":row.cost.records,"nodes":row.cost.nodes,"depth":row.cost.depth})} for row in decision.assessments],
                "controller_status":control.status.value,
                "memory_record_id":control.memory_record_id,
            },"phone_cognitive_coordinator")
            workspace=self.workspace.update(workspace_id,
                expected_revision=workspace.revision,intermediates=(intermediate,),
                open_questions=() if control.status in (ControlStatus.EXECUTED,
                    ControlStatus.REPLAYED,ControlStatus.BLOCKED,ControlStatus.ABSTAINED)
                    else (control.reason,))
            if control.status in (ControlStatus.EXECUTED,ControlStatus.REPLAYED,
                                  ControlStatus.BLOCKED,ControlStatus.ABSTAINED):
                workspace=self.workspace.close(workspace_id,expected_revision=workspace.revision)
        return {
            "task_id":task_id,"planner_status":decision.status.value,
            "selected_plan_id":selected.plan_id if selected else None,
            "assessments":[{"plan_id":row.plan_id,"feasible":row.feasible,
                "reason":row.reason,"cost":(None if row.cost is None else {"steps":row.cost.steps,"candidates":row.cost.candidates,"records":row.cost.records,"nodes":row.cost.nodes,"depth":row.cost.depth})} for row in decision.assessments],
            "controller_status":control.status.value,"controller_reason":control.reason,
            "memory_record_id":control.memory_record_id,
            "strategy_record_id":outcome_record.record_id if outcome_record else None,
            "consolidation_candidates":[{"digest":row.pattern_digest,"status":row.status.value}
                for row in consolidation],
            "workspace_revision":workspace.revision,"workspace_status":workspace.status,
            "durable_state_owner":"central_phone_cognitive_coordinator",
            "worker_graph_execution":"forbidden",
        }

    def _commit_dacs_cursors(self, task_id:str, pages:Mapping[str,Any]):
        if task_id in self.committed_tasks:
            return
        updated=dict(self.dacs_cursors)
        for resource_id,page in pages.items():
            if isinstance(page,Mapping) and isinstance(page.get("next_cursor"),int):
                updated[resource_id]=page["next_cursor"]
        committed=set(self.committed_tasks); committed.add(task_id)
        payload={"schema":1,"cursors":updated,"committed_tasks":sorted(committed)}
        self.cursor_path.parent.mkdir(parents=True,exist_ok=True)
        temporary=self.cursor_path.with_suffix(".tmp")
        with temporary.open("w",encoding="utf-8") as stream:
            stream.write(json.dumps(payload,sort_keys=True,separators=(",",":")))
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary,self.cursor_path)
        self.dacs_cursors=updated; self.committed_tasks=committed

    def ingest(self, *, dataset_id:str, domain:str, experience_id:str, content:str,
               source_locator:str, revision:str, source_kind:str='user_or_dataset_source',
               budget:ResourceBudget|None=None)->dict:
        if domain not in DOMAINS:
            raise ValueError("domain is not registered in the Gaifia curriculum")
        if not all(isinstance(x,str) and x.strip() for x in
                   (dataset_id,experience_id,content,source_locator,revision)):
            raise ValueError("source identity and content are required")
        source_ref=dataset_id+":"+source_locator
        task_id="ingest:"+hashlib.sha256((dataset_id+"|"+experience_id).encode()).hexdigest()
        audit_id="phone-coordinator-audit:"+hashlib.sha256(task_id.encode()).hexdigest()
        prior_audit=self.store.get(audit_id)
        if prior_audit is not None:
            payload=prior_audit.payload
            self._commit_dacs_cursors(task_id,payload.get("dacs_pages",{}))
            return {"status":"replayed","accepted_record_ids":payload.get("accepted_record_ids",[]),
                "inquiry_candidate_ids":payload.get("inquiry_candidate_ids",[]),
                "rejected":payload.get("rejected",[]),"worker_count":len(payload.get("worker_proposals",[])),
                "audit_record_id":audit_id,
                "cognitive_controller_status":payload.get("cognitive_controller",{}).get("status"),
                "cognitive_controller_record_id":payload.get("cognitive_controller",{}).get("memory_record_id"),
                "durable_state_mutated_by_workers":False}
        parsed_task=parse_controlled_utterance(content)
        controller_result=self.controller.run("phone-ingest:"+task_id,parsed_task.intent,
            graph=None,budget=ResourceBudget(max_steps=1000,max_candidates=100))
        workspace_task_id="phone-workspace:"+task_id
        workspace_state=self.workspace.current(workspace_task_id)
        if workspace_state is None:
            workspace_state=self.workspace.create(workspace_task_id,
                "Interpret and validate source evidence for "+domain)
        operations=["capture_evidence","generate_inquiry","profile_lexicon","route_learning","reason_over_observations","inspect_memory","audit_proposals"]
        if domain not in ("programming","software_engineering","computer_science"):
            operations.append("parse_language")
        if domain in ("programming","software_engineering","computer_science","engineering",
                      "mathematics","formal_sciences"):
            operations.append("analyze_source")
        # DACS performs metadata-only routing for this task's own dataset
        # partition. Payloads remain cold until the delegated worker asks for
        # its bounded JSONL page.
        eligible=list(self.dacs.select_for_task(dataset_id,domain,limit=2))
        if eligible:
            offset=int(task_id[-8:],16)%len(eligible)
            eligible=eligible[offset:]+eligible[:offset]
        resource_ids=tuple(x.resource_id for x in eligible)
        envelope=TaskEnvelope(task_id=task_id,
            goal="interpret one untrusted source observation and propose evidence-linked records",
            domain=domain,context_refs=(source_ref,),allowed_operations=tuple(operations),
            success_conditions=("provenance_preserved","proposal_verified","shared_state_committed"),
            worker_budget={"max_steps":1000},resource_ids=resource_ids,
            resource_cursors={key:self.dacs_cursors.get(key,0) for key in resource_ids})
        shared={"dataset_id":dataset_id,"experience_id":experience_id,"content":content,"source_locator":source_locator,"store":self.store}
        result=SequentialSpecialistCoordinator(self.registry,shared,dacs=self.dacs).execute(
            envelope,budget=budget or ResourceBudget(max_steps=10000,max_candidates=1000,max_records=1000))
        accepted=[]
        inquiry_ids=[]
        rejected=[]
        language_parsed=False
        critic_proposal=next((x for x in result["proposals"] if x.worker_id=="95-critic"),None)
        critic_body=critic_proposal.result if critic_proposal is not None else None
        critic_payload=critic_body.get("payload",{}) if isinstance(critic_body,Mapping) else {}
        critic_verified=bool(critic_proposal is not None
            and critic_proposal.status=="proposed"
            and critic_proposal.evidence_refs==(source_ref,)
            and not critic_proposal.unresolved
            and isinstance(critic_body,Mapping)
            and critic_body.get("kind")=="critic_audit"
            and isinstance(critic_payload,Mapping)
            and critic_payload.get("status")=="verified")
        for proposal in result["proposals"]:
            body=proposal.result
            if proposal.worker_id=="95-critic":
                if critic_verified:
                    record_id="phone-critic-audit:"+hashlib.sha256(
                        (dataset_id+"|"+experience_id).encode()).hexdigest()
                    if self.store.get(record_id) is None:
                        self.store.add(CognitiveRecord(record_id,"critic_audit",dict(critic_payload),
                            Provenance(dataset_id,"phone_critic",self.VERSION,source_locator)))
                    accepted.append(record_id)
                else:
                    rejected.append({"worker":proposal.worker_id,"reason":"critic verification failed"})
                continue
            if not critic_verified:
                rejected.append({"worker":proposal.worker_id,"reason":"no verified critic approval; proposal not committed"})
                continue
            if proposal.status!="proposed" or not isinstance(body,Mapping):
                rejected.append({"worker":proposal.worker_id,"reason":proposal.status})
                continue
            if proposal.evidence_refs!=(source_ref,):
                rejected.append({"worker":proposal.worker_id,"reason":"evidence reference mismatch"})
                continue
            kind=body.get("kind"); payload=body.get("payload")
            if kind=="inquiry_candidate":
                if language_parsed or not isinstance(payload,dict): continue
                queue=self.store.path.parent/"inquiry-queue.jsonl"
                candidate_id="inquiry:"+hashlib.sha256((dataset_id+"|"+experience_id).encode()).hexdigest()
                exists=False
                if queue.is_file():
                    for line in queue.read_text(encoding="utf-8").splitlines()[-1000:]:
                        try:
                            if json.loads(line).get("candidate_id")==candidate_id: exists=True; break
                        except ValueError: continue
                if not exists and (not queue.exists() or queue.stat().st_size<10*1024*1024):
                    candidate={"candidate_id":candidate_id,"status":"open","autonomy_level":"A1_candidate_only",
                        "question":payload.get("question"),"trigger":payload.get("trigger"),
                        "dataset_id":dataset_id,"source_locator":source_locator,
                        "observation_digest":payload.get("observation_digest"),
                        "execution_permission":"none","created_at_ns":time.time_ns()}
                    queue.parent.mkdir(parents=True,exist_ok=True)
                    with queue.open("a",encoding="utf-8") as stream:
                        stream.write(json.dumps(candidate,sort_keys=True,ensure_ascii=False)+"\n")
                        stream.flush(); os.fsync(stream.fileno())
                    inquiry_ids.append(candidate_id)
                continue
            if proposal.unresolved:
                rejected.append({"worker":proposal.worker_id,"reason":"unresolved proposal"})
                continue
            if kind not in ("source_observation","language_observation","programming_structure_observation",
                    "lexical_observation","reasoning_snapshot","memory_context","learning_route"):
                rejected.append({"worker":proposal.worker_id,"reason":"proposal kind is not promotable"})
                continue
            if not isinstance(payload,dict):
                rejected.append({"worker":proposal.worker_id,"reason":"proposal payload is not structured"})
                continue
            record_id="phone-observation:"+hashlib.sha256(
                (dataset_id+"|"+experience_id+"|"+str(kind)).encode()).hexdigest()
            if self.store.get(record_id) is None:
                self.store.add(CognitiveRecord(record_id,kind,payload,
                    Provenance(dataset_id,source_kind,revision,source_locator)))
            accepted.append(record_id)
            if kind=="language_observation": language_parsed=True
        unresolved_questions=tuple(sorted({question for proposal in result["proposals"]
            for question in proposal.unresolved}))
        workspace_result=workspace_state
        if workspace_state.status=="active":
            intermediate=Intermediate("worker-proposals:"+task_id,"specialist_proposals",
                {"proposal_digests":[x.digest for x in result["proposals"]],
                 "accepted_record_ids":accepted,"inquiry_candidate_ids":inquiry_ids,
                 "unresolved":list(unresolved_questions)},
                "phone_cognitive_coordinator",(source_ref,))
            workspace_result=self.workspace.update(workspace_task_id,
                expected_revision=workspace_state.revision,intermediates=(intermediate,),
                open_questions=())
            workspace_result=self.workspace.close(workspace_task_id,
                expected_revision=workspace_result.revision)
        audit_payload={"coordinator_version":self.VERSION,"task_id":task_id,
            "worker_proposals":[{"worker":x.worker_id,"digest":x.digest,"status":x.status} for x in result["proposals"]],
            "accepted_record_ids":accepted,"inquiry_candidate_ids":inquiry_ids,"rejected":rejected,
            "shared_budget":result.get("shared_budget",{}),"dacs_pages":result.get("dacs_pages",{}),
            "cognitive_controller":{"status":controller_result.status.value,
                "memory_record_id":controller_result.memory_record_id,"reason":controller_result.reason},
            "cognitive_workspace":{"task_id":workspace_result.task_id,
                "revision":workspace_result.revision,"status":workspace_result.status,
                "open_questions":list(workspace_result.open_questions)},
            "critic_verification":{"status":"verified" if critic_verified else "rejected",
                "proposal_digest":critic_proposal.digest if critic_proposal is not None else None},
            "durable_state_mutated_by_workers":False,"controller_committed":True}
        if self.store.get(audit_id) is None:
            self.store.add(CognitiveRecord(audit_id,"coordinator_audit",audit_payload,
                Provenance(dataset_id,"phone_coordinator",self.VERSION,source_locator)))
        if accepted or inquiry_ids:
            self._commit_dacs_cursors(task_id,result.get("dacs_pages",{}))
        return {"status":"committed" if accepted or inquiry_ids else "observation_only",
            "accepted_record_ids":accepted,"inquiry_candidate_ids":inquiry_ids,"rejected":rejected,
            "worker_count":len(result["proposals"]),"shared_budget":result.get("shared_budget",{}),
            "audit_record_id":audit_id,"durable_state_mutated_by_workers":False}
