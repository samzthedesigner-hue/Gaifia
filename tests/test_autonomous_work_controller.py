import pytest

from gaifia.autonomous_work_controller import (
    AutonomousWorkController, AutonomousWorkPlan, WorkAssessment, WorkSubgoal,
)
from gaifia.core import GaifiaError, stable_digest


def _plan():
    return AutonomousWorkPlan(
        "research-plan-1", "Investigate a question and produce a verified report",
        "research",
        (
            WorkSubgoal(
                "gather", "Gather primary evidence", "research",
                success_conditions=("sources reviewed",),
                evidence_requirements=("primary-source-1",),
                allowed_operations=("read_source",), max_attempts=2,
            ),
            WorkSubgoal(
                "synthesise", "Synthesize and cross-check findings", "reasoning",
                dependencies=("gather",),
                success_conditions=("claims cross-checked",),
                evidence_requirements=("synthesis-report",),
                allowed_operations=("compare_evidence", "write_report"), max_attempts=2,
            ),
        ),
        source_revision="a" * 40,
    )


def _assessment(ref):
    return WorkAssessment(
        True, 0.95, (ref,), stable_digest({"evidence": ref}),
    )


def test_long_horizon_work_advances_and_resumes_from_durable_subgoal_boundaries(tmp_path):
    plan = _plan()
    controller = AutonomousWorkController(plan, tmp_path / "work.json")
    calls = []

    def execute(subgoal, context, attempt):
        calls.append(subgoal.subgoal_id)
        return {"subgoal": subgoal.subgoal_id, "attempt": attempt}

    def evaluate(subgoal, execution, context):
        return _assessment("primary-source-1" if subgoal.subgoal_id == "gather" else "synthesis-report")

    first = controller.advance(execute, evaluate, max_subgoals=1)
    assert first["status"] == "running"
    assert first["completed"] == ("gather",)
    resumed = AutonomousWorkController(plan, tmp_path / "work.json")
    second = resumed.advance(execute, evaluate, max_subgoals=1)
    assert second["status"] == "completed"
    assert second["completed"] == ("gather", "synthesise")
    assert calls == ["gather", "synthesise"]


def test_uncertain_or_low_confidence_work_is_not_committed_as_complete(tmp_path):
    controller = AutonomousWorkController(_plan(), tmp_path / "uncertain.json")

    def execute(subgoal, context, attempt):
        return {"candidate": "partial"}

    def evaluate(subgoal, execution, context):
        return WorkAssessment(
            True, 0.99, ("primary-source-1",), stable_digest(execution),
            uncertainty=("source independence not established",),
        )

    result = controller.advance(execute, evaluate)
    assert result["status"] == "needs_information"
    assert result["completed"] == ()
    assert result["results"]["gather"]["status"] == "needs_information"


def test_checkpoint_is_bound_to_the_exact_plan_revision(tmp_path):
    path = tmp_path / "work.json"
    controller = AutonomousWorkController(_plan(), path)
    other = AutonomousWorkPlan(
        "research-plan-1", "A changed goal", "research", _plan().subgoals,
        source_revision="b" * 40,
    )
    with pytest.raises(GaifiaError, match="different frozen plan"):
        AutonomousWorkController(other, path)


def test_failed_subgoal_retries_with_attempt_history_and_does_not_skip_dependency(tmp_path):
    controller = AutonomousWorkController(_plan(), tmp_path / "retry.json")
    attempts = []

    def execute(subgoal, context, attempt):
        attempts.append(attempt)
        return {"attempt": attempt}

    def evaluate(subgoal, execution, context):
        if execution["attempt"] == 1:
            return WorkAssessment(False, 0.2, (), stable_digest(execution), reason="evidence missing")
        return _assessment("primary-source-1")

    first = controller.advance(execute, evaluate)
    assert first["status"] == "failed"
    assert first["completed"] == ()
    second = controller.advance(execute, evaluate)
    assert second["completed"] == ("gather",)
    assert attempts == [1, 2]


def test_pause_is_recorded_only_at_a_durable_subgoal_boundary(tmp_path):
    controller = AutonomousWorkController(_plan(), tmp_path / "paused.json")
    result = controller.advance(
        lambda *_: {"ignored": True},
        lambda *_: _assessment("primary-source-1"),
        pause_requested=lambda: True,
    )
    assert result["status"] == "paused"
    assert result["completed"] == ()

def test_shared_memory_commit_callback_runs_only_after_evidence_gated_success(tmp_path):
    controller = AutonomousWorkController(_plan(), tmp_path / "commit.json")
    committed = []

    def execute(subgoal, context, attempt):
        return {"subgoal": subgoal.subgoal_id}

    def evaluate(subgoal, execution, context):
        return _assessment("primary-source-1")

    result = controller.advance(
        execute, evaluate, commit_learning=lambda subgoal, execution, assessment:
        committed.append((subgoal.subgoal_id, assessment.output_digest)),
    )
    assert result["completed"] == ("gather",)
    assert len(committed) == 1
    assert committed[0][0] == "gather"

