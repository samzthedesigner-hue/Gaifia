import pytest

from gaifia.core import GaifiaError, RecordStatus
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.programming_learner import (
    ProgrammingTask, ProgrammingTestCase, RestrictedPythonEvaluator,
    evaluate_programming_task, learn_programming_task,
)


def task(source="def add(a, b):\n    return a + b\n", expected=5, task_id="add-two"):
    return ProgrammingTask(
        task_id, "Add two integers.", "python", source,
        (ProgrammingTestCase((2, 3), expected),),
        "fixture/mbpp", "1" * 40, "mbpp:task-1",
    )


def test_restricted_interpreter_runs_bounded_function_and_loop():
    source = """def sum_to(n):
    values = []
    for value in range(1, n + 1):
        values.append(value)
    return sum(values)
"""
    engine = RestrictedPythonEvaluator()
    assert engine.execute(source, (5,)) == 15


def test_restricted_interpreter_supports_conditions_and_comparisons():
    source = """def classify(value):
    if value < 0:
        return "negative"
    elif value == 0:
        return "zero"
    else:
        return "positive"
"""
    engine = RestrictedPythonEvaluator()
    assert engine.execute(source, (-1,)) == "negative"
    assert engine.execute(source, (0,)) == "zero"
    assert engine.execute(source, (1,)) == "positive"


@pytest.mark.parametrize("source", [
    "import os\ndef solve(x):\n    return x\n",
    "def solve(x):\n    return open('/tmp/x').read()\n",
    "def solve(x):\n    return x.__class__\n",
    "def solve(x):\n    return eval(x)\n",
    "def solve(x):\n    return [v for v in x]\n",
])
def test_restricted_interpreter_blocks_imports_io_reflection_and_unapproved_syntax(source):
    with pytest.raises(GaifiaError):
        RestrictedPythonEvaluator().execute(source, (1,))


def test_restricted_interpreter_enforces_step_and_loop_budgets():
    source = "def loop(n):\n    while True:\n        n += 1\n    return n\n"
    with pytest.raises(GaifiaError, match="step budget|while-loop budget"):
        RestrictedPythonEvaluator(max_steps=40, max_loop_iterations=100).execute(source, (0,))


def test_restricted_interpreter_rejects_oversized_range_before_iteration():
    source = "def loop(n):\n    total = 0\n    for value in range(n):\n        total += value\n    return total\n"
    with pytest.raises(GaifiaError, match="range exceeds loop budget"):
        RestrictedPythonEvaluator(max_loop_iterations=10).execute(source, (100,))


def test_evaluation_requires_every_declared_test_to_pass():
    candidate = ProgrammingTask(
        "sum-check", "Sum two values.", "python",
        "def add(a, b):\n    return a + b\n",
        (ProgrammingTestCase((2, 3), 5), ProgrammingTestCase((4, 6), 10)),
        "fixture/mbpp", "1" * 40, "mbpp:sum",
    )
    report = evaluate_programming_task(candidate)
    assert report.passed is True
    assert report.tests_run == 2
    assert report.tests_passed == 2
    assert len(report.report_digest) == 64


def test_failed_programming_procedure_is_not_learned(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    result = learn_programming_task(store, task(expected=99))
    assert result.status == "rejected"
    assert result.record_id is None
    assert store.records() == ()


def test_verified_programming_procedure_is_learned_with_provenance(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    result = learn_programming_task(store, task())
    assert result.status == "learned"
    row = store.get(result.record_id)
    assert row.status is RecordStatus.ACTIVE
    assert row.provenance.source_id == "fixture/mbpp"
    assert row.payload["cognitive_value"]["kind"] == "programming_procedure"
    assert row.payload["cognitive_value"]["data"]["source_sha256"] == result.evaluation.source_sha256
    repeated = learn_programming_task(store, task())
    assert repeated.status == "already_learned"
    assert len(store.records()) == 1


def test_relearned_programming_procedure_uses_a_new_versioned_record(tmp_path):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    first = learn_programming_task(store, task())
    store.replace_status(first.record_id, RecordStatus.RETRACTED)
    revised = task(
        source="def add(a, b):\n    result = a + b\n    return result\n",
        task_id="add-two",
    )
    second = learn_programming_task(store, revised)
    assert second.status == "learned"
    assert second.record_version == 2
    row = store.get(second.record_id)
    assert row.payload["supersedes_record_id"] == first.record_id
    assert row.record_id != first.record_id


def test_programming_task_requires_typed_nonempty_tests():
    with pytest.raises(GaifiaError, match="at least one typed test"):
        ProgrammingTask(
            "empty", "No tests.", "python", "def f():\n    return 1\n",
            (), "fixture", "1", "row:1",
        )
