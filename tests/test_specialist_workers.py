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

def test_worker_failure_is_isolated_and_next_worker_still_runs():
    called=[]
    registry=SpecialistRegistry()
    def fail(task,shared,budget):
        raise RuntimeError("worker-specific failure")
    def succeed(task,shared,budget):
        called.append("success")
        return {"status":"proposed","result":"recovered"}
    registry.register(WorkerSpec("a-failing",("math",),("infer",),fail))
    registry.register(WorkerSpec("b-success",("math",),("infer",),succeed))
    envelope=TaskEnvelope("t3","solve","math",(),("infer",),(),{})
    result=SequentialSpecialistCoordinator(registry,{}).execute(envelope)
    assert [p.status for p in result["proposals"]]==["failed","proposed"]
    assert called==["success"]
    assert result["durable_state_mutated"] is False


def test_budget_cancellation_stops_later_specialists():
    called=[]
    registry=SpecialistRegistry()
    def cancel(task,shared,budget):
        budget.consume_steps(1)
        budget.cancel("operator cancelled task")
        budget.consume_steps(1)
    def should_not_run(task,shared,budget):
        called.append(True)
        return {"status":"proposed"}
    registry.register(WorkerSpec("a-cancel",("math",),("infer",),cancel))
    registry.register(WorkerSpec("b-later",("math",),("infer",),should_not_run))
    envelope=TaskEnvelope("t4","solve","math",(),("infer",),(),{})
    budget=ResourceBudget(max_steps=10)
    result=SequentialSpecialistCoordinator(registry,{}).execute(envelope,budget=budget)
    assert [p.status for p in result["proposals"]]==["cancelled"]
    assert called==[]
    assert budget.cancelled is True
    assert result["durable_state_mutated"] is False

def test_sequential_workers_receive_isolated_shared_state_copies():
    state={"counter":0}
    observed=[]
    registry=SpecialistRegistry()
    def mutate(task,shared,budget):
        observed.append(shared["counter"])
        shared["counter"]+=1
        return {"status":"proposed","result":shared["counter"]}
    registry.register(WorkerSpec("a",("math",),("infer",),mutate))
    registry.register(WorkerSpec("b",("math",),("infer",),mutate))
    envelope=TaskEnvelope("t5","solve","math",(),("infer",),(),{})
    result=SequentialSpecialistCoordinator(registry,state).execute(envelope)
    assert observed==[0,0]
    assert state=={"counter":0}
    assert result["durable_state_mutated"] is False

