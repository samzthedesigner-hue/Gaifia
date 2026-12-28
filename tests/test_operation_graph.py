import unittest
from gaifia.core import GaifiaError, ResourceBudget
from gaifia.operation_graph import (
    CostEstimate, OperationCall, OperationDefinition, OperationRegistry,
    OperationStatus, OutputRef, ValueType, execute_graph,
)

class OperationGraphTests(unittest.TestCase):
    def setUp(self):
        self.registry = OperationRegistry()
        self.registry.register(OperationDefinition(
            "add", 1, "arithmetic", {"a": ValueType.INTEGER, "b": ValueType.INTEGER},
            {"value": ValueType.INTEGER},
            lambda i, b: {"value": i["a"] + i["b"]}, CostEstimate(steps=1)))
        self.registry.register(OperationDefinition(
            "double", 1, "arithmetic", {"value": ValueType.INTEGER},
            {"value": ValueType.INTEGER},
            lambda i, b: {"value": i["value"] * 2}, CostEstimate(steps=1)))

    def test_dependency_order_and_trace(self):
        r = execute_graph([
            OperationCall("second", "double", {"value": OutputRef("first", "value")}),
            OperationCall("first", "add", {"a": 2, "b": 3})], self.registry)
        self.assertTrue(r.complete)
        self.assertEqual(r.outputs["second"]["value"], 10)
        self.assertEqual([x.operation_id for x in r.trace], ["first", "second"])
        self.assertTrue(all(x.output_digest for x in r.trace))

    def test_stable_order_for_independent_nodes(self):
        r = execute_graph([OperationCall("z", "add", {"a": 1, "b": 2}),
                           OperationCall("a", "add", {"a": 3, "b": 4})], self.registry)
        self.assertEqual([x.operation_id for x in r.trace], ["a", "z"])

    def test_cycle_rejected_before_execution(self):
        with self.assertRaisesRegex(GaifiaError, "cycle"):
            execute_graph([OperationCall("a", "double", {"value": OutputRef("b", "value")}),
                           OperationCall("b", "double", {"value": OutputRef("a", "value")})],
                          self.registry)

    def test_unknown_output_rejected(self):
        with self.assertRaisesRegex(GaifiaError, "undeclared output"):
            execute_graph([OperationCall("a", "add", {"a": 1, "b": 2}),
                           OperationCall("b", "double", {"value": OutputRef("a", "missing")})],
                          self.registry)

    def test_literal_type_mismatch(self):
        with self.assertRaisesRegex(GaifiaError, "literal input type"):
            execute_graph([OperationCall("a", "add", {"a": True, "b": 2})], self.registry)

    def test_budget_exhaustion_defers_before_handler(self):
        called = []
        registry = OperationRegistry()
        registry.register(OperationDefinition("costly", 1, "test", {},
            {"value": ValueType.INTEGER}, lambda i, b: called.append(True) or {"value": 1},
            CostEstimate(steps=3)))
        r = execute_graph([OperationCall("x", "costly", {})], registry,
                          budget=ResourceBudget(max_steps=2))
        self.assertEqual(r.status, OperationStatus.DEFERRED)
        self.assertEqual(called, [])

    def test_precondition_failure_is_contradiction(self):
        registry = OperationRegistry()
        registry.register(OperationDefinition("positive", 1, "constraint",
            {"value": ValueType.INTEGER}, {"ok": ValueType.BOOLEAN},
            lambda i, b: {"ok": True}, precondition=lambda i: i["value"] > 0))
        r = execute_graph([OperationCall("p", "positive", {"value": -1})], registry)
        self.assertEqual(r.status, OperationStatus.CONTRADICTION)

    def test_bad_handler_output_fails_closed(self):
        registry = OperationRegistry()
        registry.register(OperationDefinition("bad", 1, "test", {},
            {"value": ValueType.INTEGER}, lambda i, b: {"value": "wrong"}))
        self.assertEqual(execute_graph([OperationCall("x", "bad", {})], registry).status,
                         OperationStatus.FAILED)

    def test_effectful_operations_rejected(self):
        with self.assertRaisesRegex(GaifiaError, "pure operations"):
            OperationDefinition("unsafe", 1, "external", {}, {"ok": ValueType.BOOLEAN},
                                lambda i, b: {"ok": True}, pure=False)

    def test_postcondition_failure_does_not_publish_output(self):
        registry = OperationRegistry()
        registry.register(OperationDefinition("checked", 1, "test", {},
            {"value": ValueType.INTEGER}, lambda i, b: {"value": 7},
            postcondition=lambda i, o: o["value"] == 8))
        r = execute_graph([OperationCall("x", "checked", {})], registry)
        self.assertEqual(r.status, OperationStatus.CONTRADICTION)
        self.assertNotIn("x", r.outputs)

if __name__ == "__main__":
    unittest.main()
