"""Coordinated internal specialist workers over one shared cognitive state.

Workers are deterministic task roles, not independent models or agents. They
receive bounded task envelopes and return proposals; only the coordinator may
commit durable changes.
"""
from __future__ import annotations
from dataclasses import dataclass
from concurrent.futures import CancelledError, ThreadPoolExecutor, as_completed
import copy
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
        try:
            shared_snapshot = _snapshot_shared_state(self.shared_state)
        except Exception as exc:
            raise GaifiaError("specialist workers require a copyable read-only shared-state snapshot") from exc
        for spec in workers:
            if active.cancelled:
                break
            if not set(spec.operations).issubset(set(envelope.allowed_operations)):
                continue
            before=active.steps_used,active.candidates_used,active.records_used
            try:
                payload=spec.handler(envelope,copy.deepcopy(shared_snapshot),active)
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
                      "status":"cancelled" if active.cancelled else "budget_exhausted",
                      "result":None,"evidence_refs":(),"assumptions":(),
                      "unresolved":(str(exc),),"proposed_changes":(),
                      "resource_use":{"steps":active.steps_used-before[0],
                      "candidates":active.candidates_used-before[1],"records":active.records_used-before[2]}}
                proposals.append(WorkerProposal(**body,digest=stable_digest(body)))
                if active.cancelled:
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


class _WorkerBudgetView:
    """Per-worker counters layered over one thread-safe shared budget."""
    def __init__(self, shared: ResourceBudget, limits: Mapping[str, int]):
        self._shared = shared
        self._limits = dict(limits)
        for key, value in self._limits.items():
            if key not in {"steps", "candidates", "records"} or isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise GaifiaError("worker budgets must use non-negative steps/candidates/records")
        self.steps_used = 0
        self.candidates_used = 0
        self.records_used = 0

    @property
    def cancelled(self): return self._shared.cancelled
    @property
    def cancel_reason(self): return self._shared.cancel_reason
    @property
    def max_steps(self): return self._limits.get("steps", self._shared.max_steps)
    @property
    def max_candidates(self): return self._limits.get("candidates", self._shared.max_candidates)
    @property
    def max_records(self): return self._limits.get("records", self._shared.max_records)
    @property
    def max_depth(self): return self._shared.max_depth
    @property
    def max_wall_seconds(self): return self._shared.max_wall_seconds

    def cancel(self, reason="task cancelled"):
        self._shared.cancel(reason)

    def consume_steps(self, amount=1, *, depth=0):
        limit = self._limits.get("steps")
        if limit is not None and self.steps_used + amount > limit:
            raise BudgetExceeded("worker step budget exhausted")
        self._shared.consume_steps(amount, depth=depth)
        self.steps_used += amount

    def consume_candidate(self, amount=1):
        limit = self._limits.get("candidates")
        if limit is not None and self.candidates_used + amount > limit:
            raise BudgetExceeded("worker candidate budget exhausted")
        self._shared.consume_candidate(amount)
        self.candidates_used += amount

    def consume_record(self, amount=1):
        limit = self._limits.get("records")
        if limit is not None and self.records_used + amount > limit:
            raise BudgetExceeded("worker record budget exhausted")
        self._shared.consume_record(amount)
        self.records_used += amount

    def snapshot_usage(self):
        return {"steps": self.steps_used, "candidates": self.candidates_used,
                "records": self.records_used, "cancelled": self.cancelled}


class _ReadOnlyStoreSnapshot:
    """Minimal immutable record view for workers delegated from a shared store."""
    def __init__(self, records):
        frozen = copy.deepcopy(tuple(records))
        self._records = {record.record_id: record for record in frozen}

    def get(self, record_id):
        return self._records.get(record_id)

    def records(self, *, status=None):
        rows = (record for record in self._records.values()
                if status is None or record.status is status)
        return tuple(sorted(rows, key=lambda record: record.record_id))


def _snapshot_shared_state(shared_state):
    if callable(getattr(shared_state, "records", None)):
        return _ReadOnlyStoreSnapshot(shared_state.records())
    return copy.deepcopy(shared_state)


class BoundedParallelSpecialistCoordinator:
    """Optional bounded parallel delegation with isolated read-only state copies."""
    def __init__(self, registry: SpecialistRegistry, shared_state: Any,
                 *, max_workers: int = 2):
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or not 1 <= max_workers <= 4:
            raise GaifiaError("parallel worker count must be within 1..4")
        self.registry = registry
        self.shared_state = shared_state
        self.max_workers = max_workers

    def execute(self, envelope: TaskEnvelope, *, budget: ResourceBudget | None = None):
        active = budget or ResourceBudget()
        workers = tuple(
            spec for spec in self.registry.candidates(envelope.domain)
            if set(spec.operations).issubset(set(envelope.allowed_operations))
        )
        if not workers:
            return {"status": "permission_or_operation_blocked", "proposals": [],
                    "durable_state_mutated": False}
        try:
            shared_snapshot = _snapshot_shared_state(self.shared_state)
        except Exception as exc:
            raise GaifiaError("parallel workers require a copyable read-only shared-state snapshot") from exc

        def run_one(spec):
            view = _WorkerBudgetView(active, envelope.worker_budget)
            if active.cancelled:
                body = {"worker_id": spec.worker_id, "task_id": envelope.task_id,
                        "status": "cancelled", "result": None, "evidence_refs": (),
                        "assumptions": (), "unresolved": (active.cancel_reason or "task cancelled",),
                        "proposed_changes": (), "resource_use": view.snapshot_usage()}
                return WorkerProposal(**body, digest=stable_digest(body))
            try:
                local_state = copy.deepcopy(shared_snapshot)
                payload = spec.handler(envelope, local_state, view)
                if not isinstance(payload, Mapping):
                    raise GaifiaError("worker must return a mapping")
                changes = payload.get("proposed_changes", ())
                if not isinstance(changes, (list, tuple)):
                    raise GaifiaError("proposed changes must be a sequence")
                body = {
                    "worker_id": spec.worker_id, "task_id": envelope.task_id,
                    "status": str(payload.get("status", "proposed")),
                    "result": payload.get("result"),
                    "evidence_refs": tuple(payload.get("evidence_refs", ())),
                    "assumptions": tuple(payload.get("assumptions", ())),
                    "unresolved": tuple(payload.get("unresolved", ())),
                    "proposed_changes": tuple(changes),
                    "resource_use": view.snapshot_usage(),
                }
            except BudgetExceeded as exc:
                body = {
                    "worker_id": spec.worker_id, "task_id": envelope.task_id,
                    "status": "cancelled" if active.cancelled else "budget_exhausted",
                    "result": None, "evidence_refs": (), "assumptions": (),
                    "unresolved": (str(exc),), "proposed_changes": (),
                    "resource_use": view.snapshot_usage(),
                }
            except Exception as exc:
                body = {
                    "worker_id": spec.worker_id, "task_id": envelope.task_id,
                    "status": "failed", "result": None, "evidence_refs": (),
                    "assumptions": (), "unresolved": (str(exc),),
                    "proposed_changes": (), "resource_use": view.snapshot_usage(),
                }
            return WorkerProposal(**body, digest=stable_digest(body))

        proposals = []
        with ThreadPoolExecutor(max_workers=self.max_workers,
                                thread_name_prefix="gaifia-specialist") as pool:
            futures = {pool.submit(run_one, spec): spec.worker_id for spec in workers}
            for future in as_completed(futures):
                if future.cancelled():
                    continue
                try:
                    proposals.append(future.result())
                except CancelledError:
                    continue
                if active.cancelled:
                    for pending in futures:
                        if not pending.done():
                            pending.cancel()
        proposals.sort(key=lambda proposal: proposal.worker_id)
        return {
            "status": "cancelled" if active.cancelled else ("proposals_ready" if proposals else "permission_or_operation_blocked"),
            "proposals": proposals,
            "shared_budget": active.snapshot_usage(),
            "durable_state_mutated": False,
            "max_workers": self.max_workers,
        }


__all__=["BoundedParallelSpecialistCoordinator","SequentialSpecialistCoordinator","SpecialistRegistry","TaskEnvelope","WorkerProposal","WorkerSpec"]
