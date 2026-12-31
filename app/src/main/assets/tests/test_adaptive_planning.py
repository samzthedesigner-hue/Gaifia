import unittest
import tempfile
from pathlib import Path

from gaifia.core import GaifiaError, ResourceBudget
from gaifia.g35_operation_runtime import (
    CognitiveValue, ExecutionResult, ExecutionStatus, OperationEffect,
    OperationGraph, OperationNode, OperationRegistry, OperationSpec, OutputRef,
)
from gaifia.adaptive_planning import AdaptivePlanner, PlanCandidate, PlanStatus
from gaifia.persistent_store import PersistentCognitiveStore


def setup_registry():
    registry = OperationRegistry()
    registry.register(OperationSpec("slow", "1", "test", {"x": "integer"},
        "integer", estimated_steps=8),
        lambda values, budget: CognitiveValue("integer", values["x"].data + 1))
    registry.register(OperationSpec("fast", "1", "test", {"x": "integer"},
        "integer", estimated_steps=1),
        lambda values, budget: CognitiveValue("integer", values["x"].data + 2))
    registry.register(OperationSpec("text", "1", "test", {"x": "integer"},
        "text", estimated_steps=0),
        lambda values, budget: CognitiveValue("text", str(values["x"].data)))
    registry.register(OperationSpec("external", "1", "test", {}, "done",
        effect=OperationEffect.EXTERNAL),
        lambda values, budget: CognitiveValue("done", True))
    return registry


def candidate(plan_id, operation="fast"):
    return PlanCandidate(plan_id, OperationGraph(plan_id, (
        OperationNode("result", operation, {
            "x": CognitiveValue("integer", 4)
        } if operation != "external" else {}),
    )))


class AdaptivePlanningTests(unittest.TestCase):
    def setUp(self):
        self.registry = setup_registry()
        self.planner = AdaptivePlanner(self.registry)

    def test_selects_lowest_declared_cost(self):
        decision = self.planner.select((candidate("slow", "slow"),
                                        candidate("fast", "fast")))
        self.assertEqual(decision.status, PlanStatus.SELECTED)
        self.assertEqual(decision.selected.plan_id, "fast")

    def test_rejects_wrong_output_kind(self):
        decision = self.planner.select((candidate("text", "text"),),
                                       target_output_kind="integer")
        self.assertEqual(decision.status, PlanStatus.NO_FEASIBLE_PLAN)
        self.assertIn("output kind", decision.assessments[0].reason)

    def test_effect_policy_blocks_external_operation(self):
        decision = self.planner.select((candidate("external", "external"),))
        self.assertFalse(decision.assessments[0].feasible)
        self.assertIn("effect not allowed", decision.assessments[0].reason)

    def test_invalid_forward_reference_is_rejected(self):
        graph = OperationGraph("bad", (
            OperationNode("first", "slow", {"x": OutputRef("later")}),
            OperationNode("later", "fast", {"x": CognitiveValue("integer", 1)}),
        ))
        decision = self.planner.select((PlanCandidate("bad", graph),))
        self.assertFalse(decision.assessments[0].feasible)
        self.assertIn("forward or missing", decision.assessments[0].reason)

    def test_budget_filters_expensive_candidate(self):
        decision = self.planner.select((candidate("slow", "slow"),
                                        candidate("fast", "fast")),
                                       budget=ResourceBudget(max_steps=3))
        self.assertEqual(decision.selected.plan_id, "fast")
        self.assertFalse(decision.assessments[0].feasible)

    def test_alternative_is_selected_after_failure(self):
        candidates = (candidate("slow", "slow"), candidate("fast", "fast"))
        failed = ExecutionResult(ExecutionStatus.FAILED, {}, (), "trace", "handler failed")
        decision = self.planner.revise(candidates, previous_plan_id="slow",
                                       previous_result=failed,
                                       attempted_plan_ids=("slow",))
        self.assertEqual(decision.selected.plan_id, "fast")

    def test_completed_plan_is_not_replaced(self):
        complete = ExecutionResult(ExecutionStatus.COMPLETE, {}, (), "trace", "done")
        decision = self.planner.revise((candidate("fast"),),
                                       previous_plan_id="fast",
                                       previous_result=complete)
        self.assertEqual(decision.status, PlanStatus.NO_ALTERNATIVE)

    def test_reproducible_selection_and_tie_break(self):
        rows = (candidate("z", "fast"), candidate("a", "fast"))
        self.assertEqual(self.planner.select(rows).selected.plan_id, "a")
        self.assertEqual(self.planner.select(rows).selected.plan_id, "a")

    def test_duplicate_plan_ids_rejected(self):
        with self.assertRaisesRegex(GaifiaError, "unique"):
            self.planner.select((candidate("same"), candidate("same")))

    def test_outcome_is_append_only_and_non_learning(self):
        with tempfile.TemporaryDirectory() as directory:
            store = PersistentCognitiveStore(Path(directory) / "memory.json")
            planner = AdaptivePlanner(self.registry, store=store)
            result = ExecutionResult(ExecutionStatus.FAILED, {}, (), "trace", "failed")
            record = planner.record_outcome(task_id="t", attempt=1,
                                            plan_id="p", result=result)
            self.assertEqual(record.kind, "strategy_observation")
            self.assertEqual(store.get(record.record_id).payload["execution_status"], "failed")
            self.assertEqual(store.get(record.record_id).payload["plan_id"], "p")


if __name__ == "__main__":
    unittest.main()
