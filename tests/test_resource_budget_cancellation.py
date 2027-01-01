import pytest

from gaifia.core import BudgetExceeded, GaifiaError, ResourceBudget


def test_budget_cancellation_stops_next_resource_consumption():
    budget = ResourceBudget(max_steps=10, max_wall_seconds=30)
    budget.consume_steps(2)
    budget.cancel("operator requested stop")
    with pytest.raises(BudgetExceeded, match="operator requested stop"):
        budget.consume_steps(1)
    assert budget.steps_used == 2
    assert budget.cancelled is True


def test_cancelled_budget_blocks_candidate_and_record_consumption():
    budget = ResourceBudget(max_candidates=10, max_records=10, max_wall_seconds=30)
    budget.cancel()
    with pytest.raises(BudgetExceeded, match="task cancelled"):
        budget.consume_candidate()
    with pytest.raises(BudgetExceeded, match="task cancelled"):
        budget.consume_record()


def test_cancellation_reason_must_be_nonempty():
    budget = ResourceBudget()
    with pytest.raises(GaifiaError, match="non-empty"):
        budget.cancel("   ")
