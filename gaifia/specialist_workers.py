"""Coordinated internal specialist workers over one shared cognitive state.

Workers are deterministic task roles, not independent models or agents. They
receive bounded task envelopes and return proposals; only the coordinator may
commit durable changes.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping
import time
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest
from .dacs import DemandActivatedSubsystems

@dataclass(frozen=True, slots=True)
class TaskEnvelope:
    task_id: str
    goal: str
    domain: str
    context_refs: tuple[str,...]
    allowed_operations: tuple[str,...]
    success_conditions: tuple[str,...]
    worker_budget: Mapping[str,int]
    resource_ids: tuple[str,...] = ()
    resource_cursors: Mapping[str,int] = field(default_factory=dict)
    def __post_init__(self):
        if not all(x.strip() for x in (self.task_id,self.goal,self.domain)):
            raise GaifiaError("task envelope identity and goal are required")
        if len(set(self.context_refs))!=len(self.context_refs):
            raise GaifiaError("duplicate context references")
        if len(set(self.resource_ids))!=len(self.resource_ids):
            raise GaifiaError("duplicate DACS resource references")
        if any(key not in self.resource_ids or isinstance(value,bool) or not isinstance(value,int) or value<0
               for key,value in self.resource_cursors.items()):
            raise GaifiaError("DACS cursors must be non-negative integers for requested resources")
        allowed_budget_keys={"max_steps","max_candidates","max_records","max_depth"}
        if any(key not in allowed_budget_keys or isinstance(value,bool)
               or not isinstance(value,int) or value<0
               for key,value in self.worker_budget.items()):
            raise GaifiaError("worker budget contains an unknown or invalid resource limit")

@dataclass(frozen=True, slots=True)
class WorkerProposal:
    worker_id: str
    task_id: str
    status: str
    result: Any
    evidence_refs: tuple[str,...]
    assumptions: tuple[str,...]
    unresolved: tuple[str,...]
    proposed_changes: tuple[Mapping[str,Any],...]
    resource_use: Mapping[str,int]
    digest: str

@dataclass(frozen=True, slots=True)
class WorkerSpec:
    worker_id: str
    domains: tuple[str,...]
    operations: tuple[str,...]
    handler: Callable[[TaskEnvelope,Mapping[str,Any],ResourceBudget],Mapping[str,Any]]

class SpecialistRegistry:
    def __init__(self): self._workers={}
    def register(self,spec: WorkerSpec):
        if spec.worker_id in self._workers: raise GaifiaError("duplicate specialist worker")
        if (not spec.worker_id.strip() or not spec.domains
                or any(not isinstance(domain,str) or not domain.strip() for domain in spec.domains)
                or not spec.operations or any(not isinstance(op,str) or not op.strip() for op in spec.operations)
                or not callable(spec.handler)):
            raise GaifiaError("invalid specialist worker identity, domains, operations or handler")
        self._workers[spec.worker_id]=spec
    def candidates(self,domain: str):
        return tuple(sorted((w for w in self._workers.values() if domain in w.domains),
                            key=lambda w:w.worker_id))

class _ScopedBudget:
    """Per-worker limits delegated into one shared global budget."""
    def __init__(self, global_budget: ResourceBudget, limits: Mapping[str, int]):
        self.global_budget=global_budget
        self.max_steps=min(global_budget.max_steps,int(limits.get("max_steps",global_budget.max_steps)))
        self.max_candidates=min(global_budget.max_candidates,int(limits.get("max_candidates",global_budget.max_candidates)))
        self.max_records=min(global_budget.max_records,int(limits.get("max_records",global_budget.max_records)))
        self.max_depth=min(global_budget.max_depth,int(limits.get("max_depth",global_budget.max_depth)))
        self.max_wall_seconds=global_budget.max_wall_seconds
        self._started=time.monotonic()
        self.steps_used=0
        self.candidates_used=0
        self.records_used=0

    def _check_time(self):
        if time.monotonic()-self._started>self.max_wall_seconds:
            raise BudgetExceeded("specialist worker wall-time budget exhausted")

    def consume_steps(self,amount:int=1,*,depth:int=0):
        self._check_time()
        if amount<0 or depth<0 or self.steps_used+amount>self.max_steps or depth>self.max_depth:
            raise BudgetExceeded("specialist worker step/depth budget exhausted")
        self.global_budget.consume_steps(amount,depth=depth)
        self.steps_used+=amount

    def consume_candidate(self,amount:int=1):
        self._check_time()
        if amount<0 or self.candidates_used+amount>self.max_candidates:
            raise BudgetExceeded("specialist worker candidate budget exhausted")
        self.global_budget.consume_candidate(amount)
        self.candidates_used+=amount

    def consume_record(self,amount:int=1):
        self._check_time()
        if amount<0 or self.records_used+amount>self.max_records:
            raise BudgetExceeded("specialist worker record budget exhausted")
        self.global_budget.consume_record(amount)
        self.records_used+=amount


class SequentialSpecialistCoordinator:
    """One-at-a-time delegation with one shared budget and proposal-only workers."""
    def __init__(self,registry: SpecialistRegistry,shared_state: Any, *, dacs: DemandActivatedSubsystems | None = None):
        self.registry=registry; self.shared_state=shared_state; self.dacs=dacs

    def execute(self,envelope: TaskEnvelope,*,budget: ResourceBudget | None=None):
        active=budget or ResourceBudget()
        workers=self.registry.candidates(envelope.domain)
        if not workers:
            return {"status":"unknown","reason":"no specialist is registered for this domain","proposals":[]}
        context=self.shared_state
        if self.dacs is not None:
            self.dacs.begin_task(envelope.task_id)
            try:
                resources={}
                for resource_id in envelope.resource_ids:
                    descriptor=self.dacs.catalogue.get(resource_id)
                    if descriptor is None:
                        raise GaifiaError("requested specialist resource is absent from DACS catalogue: "+resource_id)
                    if descriptor.resource_type.endswith("jsonl"):
                        resources[resource_id]=self.dacs.load_page(resource_id,
                            cursor=envelope.resource_cursors.get(resource_id,0),page_records=1,
                            max_page_bytes=64_000,max_line_bytes=64_000,
                            scope=envelope.domain,expected_version=descriptor.version)
                    else:
                        resources[resource_id]=self.dacs.load(resource_id,scope=envelope.domain)
                context=dict(self.shared_state) if isinstance(self.shared_state,Mapping) else {"shared_state":self.shared_state}
                context["__dacs_resources__"]=resources
            except Exception:
                self.dacs.end_task()
                raise
        proposals=[]
        try:
            for spec in workers:
                if not set(spec.operations).issubset(set(envelope.allowed_operations)):
                    continue
                scoped=_ScopedBudget(active,envelope.worker_budget)
                try:
                    worker_context=dict(context) if isinstance(context,Mapping) else {"shared_state":context}
                    worker_context["__prior_proposals__"]=tuple(proposals)
                    payload=spec.handler(envelope,worker_context,scoped)
                    if not isinstance(payload,Mapping): raise GaifiaError("worker must return a mapping")
                    changes=payload.get("proposed_changes",())
                    if not isinstance(changes,(list,tuple)): raise GaifiaError("proposed changes must be a sequence")
                    body={"worker_id":spec.worker_id,"task_id":envelope.task_id,
                        "status":str(payload.get("status","proposed")),"result":payload.get("result"),
                        "evidence_refs":tuple(payload.get("evidence_refs",())),
                        "assumptions":tuple(payload.get("assumptions",())),
                        "unresolved":tuple(payload.get("unresolved",())),
                        "proposed_changes":tuple(changes),
                        "resource_use":{"steps":scoped.steps_used,
                        "candidates":scoped.candidates_used,"records":scoped.records_used}}
                    proposals.append(WorkerProposal(**body,digest=stable_digest(body)))
                except Exception as exc:
                    body={"worker_id":spec.worker_id,"task_id":envelope.task_id,
                          "status":"failed","result":None,"evidence_refs":(),
                          "assumptions":(),"unresolved":(str(exc),),"proposed_changes":(),
                          "resource_use":{"steps":scoped.steps_used,
                          "candidates":scoped.candidates_used,"records":scoped.records_used}}
                    proposals.append(WorkerProposal(**body,digest=stable_digest(body)))
        finally:
            if self.dacs is not None:
                self.dacs.end_task()
        dacs_pages={}
        if self.dacs is not None:
            for resource_id,value in resources.items():
                if isinstance(value,Mapping) and "next_cursor" in value:
                    dacs_pages[resource_id]={"cursor":value.get("cursor"),
                        "next_cursor":value.get("next_cursor"),"complete":value.get("complete"),
                        "sha256":value.get("sha256"),"version":value.get("version")}
        return {"status":"proposals_ready" if proposals else "permission_or_operation_blocked",
                "proposals":proposals,"shared_budget":{"steps":active.steps_used,
                "candidates":active.candidates_used,"records":active.records_used},
                "dacs":self.dacs.stats() if self.dacs is not None else None,
                "dacs_pages":dacs_pages,"durable_state_mutated":False}

__all__=["SequentialSpecialistCoordinator","SpecialistRegistry","TaskEnvelope","WorkerProposal","WorkerSpec"]
