"""Coordinated internal specialist workers over one shared cognitive state.

Workers are deterministic task roles, not independent models or agents. They
receive bounded task envelopes and return proposals; only the coordinator may
commit durable changes.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable, Mapping
from .core import BudgetExceeded, GaifiaError, ResourceBudget, stable_digest

@dataclass(frozen=True, slots=True)
class TaskEnvelope:
    task_id: str
    goal: str
    domain: str
    context_refs: tuple[str,...]
    allowed_operations: tuple[str,...]
    success_conditions: tuple[str,...]
    worker_budget: Mapping[str,int]
    def __post_init__(self):
        if not all(x.strip() for x in (self.task_id,self.goal,self.domain)):
            raise GaifiaError("task envelope identity and goal are required")
        if len(set(self.context_refs))!=len(self.context_refs):
            raise GaifiaError("duplicate context references")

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
        if not spec.domains or not callable(spec.handler): raise GaifiaError("invalid specialist worker")
        self._workers[spec.worker_id]=spec
    def candidates(self,domain: str):
        return tuple(sorted((w for w in self._workers.values() if domain in w.domains),
                            key=lambda w:w.worker_id))

class SequentialSpecialistCoordinator:
    """One-at-a-time delegation with one shared budget and proposal-only workers."""
    def __init__(self,registry: SpecialistRegistry,shared_state: Any):
        self.registry=registry; self.shared_state=shared_state
    def execute(self,envelope: TaskEnvelope,*,budget: ResourceBudget | None=None):
        active=budget or ResourceBudget()
        workers=self.registry.candidates(envelope.domain)
        if not workers:
            return {"status":"unknown","reason":"no specialist is registered for this domain","proposals":[]}
        proposals=[]
        for spec in workers:
            if active.cancelled:
                break
            if not set(spec.operations).issubset(set(envelope.allowed_operations)):
                continue
            before=active.steps_used,active.candidates_used,active.records_used
            try:
                payload=spec.handler(envelope,self.shared_state,active)
                if not isinstance(payload,Mapping): raise GaifiaError("worker must return a mapping")
                changes=payload.get("proposed_changes",())
                if not isinstance(changes,(list,tuple)): raise GaifiaError("proposed changes must be a sequence")
                body={"worker_id":spec.worker_id,"task_id":envelope.task_id,
                    "status":str(payload.get("status","proposed")),"result":payload.get("result"),
                    "evidence_refs":tuple(payload.get("evidence_refs",())),
                    "assumptions":tuple(payload.get("assumptions",())),
                    "unresolved":tuple(payload.get("unresolved",())),
                    "proposed_changes":tuple(changes),
                    "resource_use":{"steps":active.steps_used-before[0],
                    "candidates":active.candidates_used-before[1],"records":active.records_used-before[2]}}
                proposals.append(WorkerProposal(**body,digest=stable_digest(body)))
            except BudgetExceeded as exc:
                body={"worker_id":spec.worker_id,"task_id":envelope.task_id,
                      "status":"cancelled","result":None,"evidence_refs":(),
                      "assumptions":(),"unresolved":(str(exc),),"proposed_changes":(),
                      "resource_use":{"steps":active.steps_used-before[0],
                      "candidates":active.candidates_used-before[1],"records":active.records_used-before[2]}}
                proposals.append(WorkerProposal(**body,digest=stable_digest(body)))
                break
            except Exception as exc:
                body={"worker_id":spec.worker_id,"task_id":envelope.task_id,
                      "status":"failed","result":None,"evidence_refs":(),
                      "assumptions":(),"unresolved":(str(exc),),"proposed_changes":(),
                      "resource_use":{"steps":active.steps_used-before[0],
                      "candidates":active.candidates_used-before[1],"records":active.records_used-before[2]}}
                proposals.append(WorkerProposal(**body,digest=stable_digest(body)))
        return {"status":"proposals_ready" if proposals else "permission_or_operation_blocked",
                "proposals":proposals,"shared_budget":{"steps":active.steps_used,
                "candidates":active.candidates_used,"records":active.records_used},
                "durable_state_mutated":False}

__all__=["SequentialSpecialistCoordinator","SpecialistRegistry","TaskEnvelope","WorkerProposal","WorkerSpec"]
