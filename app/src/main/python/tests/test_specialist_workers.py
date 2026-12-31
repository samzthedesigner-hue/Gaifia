from gaifia.specialist_workers import (
    SpecialistRegistry, WorkerSpec, TaskEnvelope, SequentialSpecialistCoordinator
)
from gaifia.core import ResourceBudget

def test_specialists_share_budget_and_return_proposals_without_mutation():
    state={"records":[]}
    registry=SpecialistRegistry()
    def worker(task,shared,budget):
        budget.consume_steps(2)
        return {"status":"proposed","result":"checked","proposed_changes":[{"kind":"concept"}]}
    registry.register(WorkerSpec("reasoner",("math",),("infer",),worker))
    envelope=TaskEnvelope("t1","solve","math",(),("infer",),("proof",),{})
    result=SequentialSpecialistCoordinator(registry,state).execute(envelope,budget=ResourceBudget(max_steps=10))
    assert result["status"]=="proposals_ready"
    assert result["shared_budget"]["steps"]==2
    assert result["durable_state_mutated"] is False
    assert state=={"records":[]}

def test_worker_is_not_called_without_explicit_operation_permission():
    called=[]
    registry=SpecialistRegistry()
    registry.register(WorkerSpec("coder",("programming",),("sandbox",),lambda *a: called.append(True) or {}))
    task=TaskEnvelope("t2","inspect","programming",(),("read",),(),{})
    result=SequentialSpecialistCoordinator(registry,{}).execute(task)
    assert result["status"]=="permission_or_operation_blocked"
    assert not called
