import threading

import pytest

from gaifia.core import BudgetExceeded, GaifiaError, ResourceBudget
from gaifia.specialist_workers import (
    BoundedParallelSpecialistCoordinator, SpecialistRegistry,
    TaskEnvelope, WorkerSpec,
)


def test_bounded_parallel_workers_run_concurrently_and_only_receive_state_copies():
    barrier = threading.Barrier(2)
    state = {"records": []}
    registry = SpecialistRegistry()

    def make_worker(name):
        def handler(task, shared, budget):
            barrier.wait(timeout=3)
            budget.consume_steps(1)
            shared["records"].append(name)
            return {"status": "proposed", "result": name}
        return handler

    registry.register(WorkerSpec("worker-a", ("science",), ("read",), make_worker("a")))
    registry.register(WorkerSpec("worker-b", ("science",), ("read",), make_worker("b")))
    envelope = TaskEnvelope(
        "parallel-1", "inspect evidence", "science", (), ("read",), (),
        {"steps": 5},
    )
    budget = ResourceBudget(max_steps=10)
    result = BoundedParallelSpecialistCoordinator(
        registry, state, max_workers=2,
    ).execute(envelope, budget=budget)

    assert result["status"] == "proposals_ready"
    assert [proposal.worker_id for proposal in result["proposals"]] == ["worker-a", "worker-b"]
    assert result["shared_budget"]["steps"] == 2
    assert result["durable_state_mutated"] is False
    assert state == {"records": []}


def test_parallel_worker_budget_is_independent_and_bounded():
    registry = SpecialistRegistry()
    def worker(task, shared, budget):
        budget.consume_steps(2)
        return {"status": "proposed"}
    registry.register(WorkerSpec("bounded", ("math",), ("infer",), worker))
    envelope = TaskEnvelope("parallel-2", "infer", "math", (), ("infer",), (), {"steps": 1})
    budget = ResourceBudget(max_steps=10)
    result = BoundedParallelSpecialistCoordinator(registry, {}).execute(envelope, budget=budget)
    assert result["proposals"][0].status == "budget_exhausted"
    assert result["shared_budget"]["steps"] == 0


def test_parallel_cancellation_stops_queued_specialists():
    called = []
    registry = SpecialistRegistry()
    def cancel(task, shared, budget):
        budget.consume_steps(1)
        budget.cancel("parallel task cancelled")
        budget.consume_steps(1)
    def later(task, shared, budget):
        called.append(True)
        return {"status": "proposed"}
    registry.register(WorkerSpec("a-cancel", ("math",), ("infer",), cancel))
    registry.register(WorkerSpec("b-later", ("math",), ("infer",), later))
    envelope = TaskEnvelope("parallel-3", "infer", "math", (), ("infer",), (), {})
    budget = ResourceBudget(max_steps=10)
    result = BoundedParallelSpecialistCoordinator(
        registry, {}, max_workers=1,
    ).execute(envelope, budget=budget)
    assert result["status"] == "cancelled"
    assert result["proposals"]
    assert all(proposal.status == "cancelled" for proposal in result["proposals"])
    assert called == []
    assert result["shared_budget"]["cancelled"] is True


def test_parallel_worker_failure_isolated_from_other_workers():
    called = []
    registry = SpecialistRegistry()
    def fail(task, shared, budget):
        raise RuntimeError("isolated failure")
    def succeed(task, shared, budget):
        called.append(True)
        return {"status": "proposed"}
    registry.register(WorkerSpec("a-fail", ("math",), ("infer",), fail))
    registry.register(WorkerSpec("b-ok", ("math",), ("infer",), succeed))
    envelope = TaskEnvelope("parallel-4", "infer", "math", (), ("infer",), (), {})
    result = BoundedParallelSpecialistCoordinator(registry, {}).execute(envelope)
    assert [proposal.status for proposal in result["proposals"]] == ["failed", "proposed"]
    assert called == [True]
    assert result["durable_state_mutated"] is False


def test_parallel_worker_count_is_hard_bounded():
    with pytest.raises(GaifiaError, match="within 1..4"):
        BoundedParallelSpecialistCoordinator(SpecialistRegistry(), {}, max_workers=5)


def test_shared_resource_budget_counts_concurrent_consumption_atomically():
    budget = ResourceBudget(max_steps=800)
    def consume():
        for _ in range(100):
            budget.consume_steps(1)
    threads = [threading.Thread(target=consume) for _ in range(8)]
    for thread in threads: thread.start()
    for thread in threads: thread.join(timeout=3)
    assert all(not thread.is_alive() for thread in threads)
    assert budget.snapshot_usage()["steps"] == 800
    with pytest.raises(BudgetExceeded):
        budget.consume_steps(1)


def test_four_parallel_workers_preserve_snapshot_and_exact_global_budget():
    barrier = threading.Barrier(4)
    shared = {"records": ["authoritative"]}
    registry = SpecialistRegistry()

    def make_worker(worker_id):
        def handler(task, state, budget):
            barrier.wait(timeout=5)
            for _ in range(50):
                budget.consume_steps(1)
            state["records"].append(worker_id)
            return {"status": "proposed", "result": worker_id}
        return handler

    for worker_id in ("worker-a", "worker-b", "worker-c", "worker-d"):
        registry.register(WorkerSpec(
            worker_id, ("science",), ("inspect",), make_worker(worker_id),
        ))
    envelope = TaskEnvelope(
        "parallel-stress", "inspect bounded evidence", "science", (),
        ("inspect",), (), {"steps": 50},
    )
    budget = ResourceBudget(max_steps=200)
    result = BoundedParallelSpecialistCoordinator(
        registry, shared, max_workers=4,
    ).execute(envelope, budget=budget)

    assert result["status"] == "proposals_ready"
    assert [item.worker_id for item in result["proposals"]] == [
        "worker-a", "worker-b", "worker-c", "worker-d",
    ]
    assert all(item.status == "proposed" for item in result["proposals"])
    assert result["shared_budget"]["steps"] == 200
    assert result["durable_state_mutated"] is False
    assert shared == {"records": ["authoritative"]}
