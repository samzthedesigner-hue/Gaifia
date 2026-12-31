import pytest

from gaifia.core import GaifiaError
from gaifia.cognitive_workspace import (
    Assumption, CognitiveWorkspace, GoalItem, Intermediate, ItemStatus,
)
from gaifia.persistent_store import PersistentCognitiveStore


def make(tmp_path, max_items=256):
    store = PersistentCognitiveStore(tmp_path / "memory.json")
    return store, CognitiveWorkspace(store, max_items=max_items)


def test_workspace_persists_revisions_and_dependencies(tmp_path):
    store, memory = make(tmp_path)
    memory.create("t1", "solve a task")
    updated = memory.update("t1", expected_revision=1,
        goals=(GoalItem("a", "derive facts"), GoalItem("b", "test result",
              depends_on=("a",))),
        assumptions=(Assumption("h1", "input is complete", confidence=.7),),
        intermediates=(Intermediate("r1", "integer", 42, "g36.add"),))
    reopened = CognitiveWorkspace(PersistentCognitiveStore(store.path))
    assert reopened.current("t1") == updated
    assert updated.revision == 2


def test_stale_revision_is_rejected(tmp_path):
    _, memory = make(tmp_path)
    memory.create("t", "goal")
    memory.update("t", expected_revision=1, open_questions=("q",))
    with pytest.raises(GaifiaError, match="stale"):
        memory.update("t", expected_revision=1)


def test_goal_cycle_is_rejected_without_commit(tmp_path):
    _, memory = make(tmp_path)
    memory.create("t", "goal")
    with pytest.raises(GaifiaError, match="cycle"):
        memory.update("t", expected_revision=1, goals=(
            GoalItem("a", "A", depends_on=("b",)),
            GoalItem("b", "B", depends_on=("a",))))
    assert memory.current("t").revision == 1


def test_missing_dependency_is_rejected(tmp_path):
    _, memory = make(tmp_path)
    memory.create("t", "goal")
    with pytest.raises(GaifiaError, match="missing"):
        memory.update("t", expected_revision=1,
                      goals=(GoalItem("a", "A", depends_on=("x",)),))


def test_challenged_assumption_prevents_close(tmp_path):
    _, memory = make(tmp_path)
    memory.create("t", "goal")
    memory.update("t", expected_revision=1,
        assumptions=(Assumption("a", "uncertain premise", confidence=.5,
                                challenged=True),))
    with pytest.raises(GaifiaError, match="challenged"):
        memory.close("t", expected_revision=2)


def test_open_questions_prevent_close(tmp_path):
    _, memory = make(tmp_path)
    memory.create("t", "goal")
    memory.update("t", expected_revision=1, open_questions=("why?",))
    with pytest.raises(GaifiaError, match="unresolved"):
        memory.close("t", expected_revision=2)


def test_close_requires_resolved_goals_and_then_is_immutable(tmp_path):
    _, memory = make(tmp_path)
    memory.create("t", "goal")
    memory.update("t", expected_revision=1,
        goals=(GoalItem("a", "finish", ItemStatus.COMPLETE),))
    closed = memory.close("t", expected_revision=2)
    assert closed.status == "closed"
    with pytest.raises(GaifiaError, match="closed"):
        memory.update("t", expected_revision=3)


def test_item_budget_enforced(tmp_path):
    _, memory = make(tmp_path, max_items=1)
    memory.create("t", "goal")
    with pytest.raises(GaifiaError, match="limit"):
        memory.update("t", expected_revision=1,
                      open_questions=("q1", "q2"))


def test_duplicate_ids_rejected(tmp_path):
    _, memory = make(tmp_path)
    memory.create("t", "goal")
    with pytest.raises(GaifiaError, match="unique"):
        memory.update("t", expected_revision=1,
                      goals=(GoalItem("x", "X"), GoalItem("x", "duplicate")))


def test_task_id_isolated(tmp_path):
    _, memory = make(tmp_path)
    memory.create("a", "goal a")
    memory.create("b", "goal b")
    assert memory.current("a").goal == "goal a"
    assert memory.current("b").goal == "goal b"
