"""G35 operation graph tests."""
import unittest
from gaifia.core import GaifiaError, ResourceBudget
from gaifia.g35_operation_runtime import (
    CognitiveValue, ExecutionPolicy, ExecutionStatus, OperationEffect,
    OperationGraph, OperationNode, OperationRegistry, OperationSpec, OutputRef,
    execute_graph,
)

def registry_for_add():
    registry = OperationRegistry()
    registry.register(OperationSpec("add-one", "1", "arithmetic",
        {"number": "integer"}, "integer", estimated_steps=2),
        lambda values, budget: CognitiveValue("integer", values["number"].data + 1))
    return registry

class G35OperationRuntimeTests(unittest.TestCase):
    def test_executes_graph_and_preserves_lineage(self):
        registry = registry_for_add()
        registry.register(OperationSpec("stringify", "1", "representation",
            {"number": "integer"}, "text"),
            lambda values, budget: CognitiveValue("text", str(values["number"].data)))
        graph = OperationGraph("chain", (
            OperationNode("n1", "add-one", {"number": CognitiveValue("integer", 4, ("episode:1",))}),
            OperationNode("n2", "stringify", {"number": OutputRef("n1")}),
        ))
        result = execute_graph(graph, registry)
        self.assertEqual(result.status, ExecutionStatus.COMPLETE)
        self.assertEqual(result.outputs["n2"].data, "5")
        self.assertEqual(result.outputs["n2"].provenance, ("episode:1",))
        self.assertEqual(len(result.trace), 2)

    def test_replay_has_same_trace_digest(self):
        graph = OperationGraph("one", (OperationNode("n1", "add-one",
            {"number": CognitiveValue("integer", 8, ("source",))}),))
        a, b = execute_graph(graph, registry_for_add()), execute_graph(graph, registry_for_add())
        self.assertEqual(a.trace_digest, b.trace_digest)
        self.assertEqual(a.outputs, b.outputs)

    def test_unknown_operation_rejected(self):
        with self.assertRaisesRegex(GaifiaError, "unregistered"):
            execute_graph(OperationGraph("bad", (OperationNode("n1", "missing", {}),)),
                          OperationRegistry())

    def test_forward_reference_rejected(self):
        graph = OperationGraph("bad", (
            OperationNode("n1", "add-one", {"number": OutputRef("n2")}),
            OperationNode("n2", "add-one", {"number": CognitiveValue("integer", 1)})))
        with self.assertRaisesRegex(GaifiaError, "later node"):
            execute_graph(graph, registry_for_add())

    def test_wrong_input_kind_rejected(self):
        graph = OperationGraph("bad", (OperationNode("n1", "add-one",
            {"number": CognitiveValue("text", "one")}),))
        with self.assertRaisesRegex(GaifiaError, "requires integer"):
            execute_graph(graph, registry_for_add())

    def test_wrong_input_names_rejected(self):
        graph = OperationGraph("bad", (OperationNode("n1", "add-one",
            {"other": CognitiveValue("integer", 1)}),))
        with self.assertRaisesRegex(GaifiaError, "input names"):
            execute_graph(graph, registry_for_add())

    def test_budget_exhaustion_defers_without_handler(self):
        called = []
        registry = OperationRegistry()
        registry.register(OperationSpec("costly", "1", "test", {}, "done", estimated_steps=1),
            lambda _, budget: called.append(True) or CognitiveValue("done", True))
        result = execute_graph(OperationGraph("budget", (OperationNode("n1", "costly", {}),)),
                               registry, budget=ResourceBudget(max_steps=0))
        self.assertEqual(result.status, ExecutionStatus.DEFERRED)
        self.assertEqual(called, [])

    def test_external_effect_blocked_by_default(self):
        called = []
        registry = OperationRegistry()
        registry.register(OperationSpec("send", "1", "external", {}, "done",
            effect=OperationEffect.EXTERNAL),
            lambda _, budget: called.append(True) or CognitiveValue("done", True))
        result = execute_graph(OperationGraph("external", (OperationNode("n1", "send", {}),)),
                               registry)
        self.assertEqual(result.status, ExecutionStatus.BLOCKED)
        self.assertEqual(called, [])

    def test_external_effect_requires_explicit_policy(self):
        registry = OperationRegistry()
        registry.register(OperationSpec("send", "1", "external", {}, "done",
            effect=OperationEffect.EXTERNAL), lambda _, budget: CognitiveValue("done", True))
        result = execute_graph(OperationGraph("external", (OperationNode("n1", "send", {}),)),
            registry, policy=ExecutionPolicy(frozenset({OperationEffect.PURE, OperationEffect.EXTERNAL})))
        self.assertEqual(result.status, ExecutionStatus.COMPLETE)

    def test_handler_failure_stops_downstream(self):
        called = []
        registry = OperationRegistry()
        registry.register(OperationSpec("fail", "1", "test", {}, "value"),
            lambda _, budget: (_ for _ in ()).throw(RuntimeError("controlled failure")))
        registry.register(OperationSpec("after", "1", "test", {"value": "value"}, "done"),
            lambda values, budget: called.append(True) or CognitiveValue("done", True))
        graph = OperationGraph("failure", (
            OperationNode("n1", "fail", {}),
            OperationNode("n2", "after", {"value": OutputRef("n1")})))
        result = execute_graph(graph, registry)
        self.assertEqual(result.status, ExecutionStatus.FAILED)
        self.assertEqual(called, [])
        self.assertIn("controlled failure", result.reason)

    def test_handler_uses_shared_budget_and_exhaustion_defers(self):
        def consume(inputs, budget):
            budget.consume_steps(5)
            return CognitiveValue("done", True)
        registry = OperationRegistry()
        registry.register(OperationSpec("budgeted", "1", "test", {}, "done"),
                          consume)
        result = execute_graph(OperationGraph("shared-budget", (
            OperationNode("n1", "budgeted", {}),)), registry,
            budget=ResourceBudget(max_steps=3))
        self.assertEqual(result.status, ExecutionStatus.DEFERRED)
        self.assertEqual(result.reason, "step/depth budget exhausted")

    def test_output_kind_contract_enforced(self):
        registry = OperationRegistry()
        registry.register(OperationSpec("bad-output", "1", "test", {}, "expected"),
            lambda _, budget: CognitiveValue("actual", 1))
        result = execute_graph(OperationGraph("output", (OperationNode("n1", "bad-output", {}),)),
                               registry)
        self.assertEqual(result.status, ExecutionStatus.FAILED)
        self.assertIn("declared expected", result.reason)

    def test_later_invalid_node_is_preflighted_before_any_handler(self):
        called = []
        registry = OperationRegistry()
        registry.register(OperationSpec("first", "1", "test", {}, "value"),
            lambda _, budget: called.append(True) or CognitiveValue("value", 1))
        registry.register(OperationSpec("second", "1", "test", {"x": "integer"}, "done"),
            lambda _, budget: CognitiveValue("done", True))
        graph = OperationGraph("preflight", (
            OperationNode("n1", "first", {}),
            OperationNode("n2", "second", {"x": CognitiveValue("text", "bad")})))
        with self.assertRaisesRegex(GaifiaError, "requires integer"):
            execute_graph(graph, registry)
        self.assertEqual(called, [])

    def test_duplicate_ids_rejected(self):
        registry = registry_for_add()
        with self.assertRaisesRegex(GaifiaError, "already registered"):
            registry.register(OperationSpec("add-one", "2", "arithmetic",
                {"number": "integer"}, "integer"), lambda _, budget: CognitiveValue("integer", 0))
        with self.assertRaisesRegex(GaifiaError, "node IDs must be unique"):
            OperationGraph("dup", (
                OperationNode("same", "add-one", {}),
                OperationNode("same", "add-one", {})))

if __name__ == "__main__":
    unittest.main()
