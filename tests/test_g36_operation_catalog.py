"""G36: existing relational inference engines through the common runtime."""
import unittest
import hashlib

from gaifia.core import Atom, ResourceBudget, Term, TermKind
from gaifia.g35_operation_runtime import (
    CognitiveValue, ExecutionStatus, OperationGraph, OperationNode, execute_graph,
)
from gaifia.operation_catalog import (
    InferenceRequest, InferenceSummary, build_core_operation_registry,
)
from gaifia.reasoning import Rule


def fixture():
    entity = "entity"
    a, b, c = (Term(name, type_name=entity) for name in ("a", "b", "c"))
    x = Term("X", TermKind.VARIABLE, entity)
    y = Term("Y", TermKind.VARIABLE, entity)
    z = Term("Z", TermKind.VARIABLE, entity)
    facts = (Atom("edge", (a, b)), Atom("edge", (b, c)))
    rule = Rule("two-hop-path", Atom("path", (x, z)),
                (Atom("edge", (x, y)), Atom("edge", (y, z))))
    return InferenceRequest(facts, (rule,))


class G36OperationCatalogTests(unittest.TestCase):
    def test_g1_and_g2_run_through_shared_executor_and_agree(self):
        request = fixture()
        results = []
        for operation_id in ("g1.forward_chain", "g2.semi_naive"):
            graph = OperationGraph(operation_id, (
                OperationNode("infer", operation_id, {
                    "request": CognitiveValue("inference_request", request, ("episode:rel-1",))
                }),
            ))
            result = execute_graph(graph, build_core_operation_registry(),
                                   budget=ResourceBudget(max_steps=1000))
            self.assertEqual(result.status, ExecutionStatus.COMPLETE)
            summary = result.outputs["infer"].data
            self.assertIsInstance(summary, InferenceSummary)
            self.assertTrue(summary.complete)
            self.assertIn("path", {fact.predicate for fact in summary.facts})
            self.assertEqual(result.outputs["infer"].provenance, ("episode:rel-1",))
            results.append(summary)
        self.assertEqual(results[0].facts, results[1].facts)

    def test_underlying_inference_consumes_the_executor_shared_budget(self):
        graph = OperationGraph("bounded-inference", (
            OperationNode("infer", "g1.forward_chain", {
                "request": CognitiveValue("inference_request", fixture())
            }),
        ))
        result = execute_graph(graph, build_core_operation_registry(),
                               budget=ResourceBudget(max_steps=1))
        self.assertEqual(result.status, ExecutionStatus.COMPLETE)
        self.assertFalse(result.outputs["infer"].data.complete)
        self.assertIn("budget exhausted", result.outputs["infer"].data.stop_reason)

    def test_verified_programming_procedure_executes_in_shared_runtime(self):
        source = "def add(a, b):\n    return a + b\n"
        procedure = {
            "language": "python", "source": source,
            "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "function_name": "add", "verified_tests": 2,
        }
        graph = OperationGraph("verified-program", (
            OperationNode("run", "g94.execute_verified_program", {
                "procedure": CognitiveValue("programming_procedure", procedure,
                                            ("programming-procedure:add-two:v1",)),
                "arguments": CognitiveValue("programming_arguments", {
                    "args": [7, 8], "kwargs": {},
                }, ("phone-user",)),
            }),
        ))
        budget = ResourceBudget(max_steps=1000)
        result = execute_graph(graph, build_core_operation_registry(), budget=budget)
        self.assertEqual(result.status, ExecutionStatus.COMPLETE)
        self.assertEqual(result.outputs["run"].data["result"], 15)
        self.assertEqual(result.outputs["run"].provenance,
                         ("programming-procedure:add-two:v1", "phone-user"))
        self.assertGreater(budget.steps_used, 1)

    def test_verified_programming_operation_rejects_tampered_source(self):
        graph = OperationGraph("tampered-program", (
            OperationNode("run", "g94.execute_verified_program", {
                "procedure": CognitiveValue("programming_procedure", {
                    "language": "python", "source": "def add(a, b):\n    return a - b\n",
                    "source_sha256": "0" * 64, "function_name": "add",
                }),
                "arguments": CognitiveValue("programming_arguments", {
                    "args": [7, 8], "kwargs": {},
                }),
            }),
        ))
        result = execute_graph(graph, build_core_operation_registry())
        self.assertEqual(result.status, ExecutionStatus.FAILED)
        self.assertIn("integrity digest", result.reason)

    def test_verified_programming_operation_consumes_shared_step_budget(self):
        source = "def spin(n):\n    while True:\n        n += 1\n    return n\n"
        procedure = {
            "language": "python", "source": source,
            "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "function_name": "spin",
        }
        graph = OperationGraph("bounded-program", (
            OperationNode("run", "g94.execute_verified_program", {
                "procedure": CognitiveValue("programming_procedure", procedure),
                "arguments": CognitiveValue("programming_arguments", {
                    "args": [0], "kwargs": {},
                }),
            }),
        ))
        result = execute_graph(
            graph, build_core_operation_registry(), budget=ResourceBudget(max_steps=20),
        )
        self.assertEqual(result.status, ExecutionStatus.DEFERRED)
        self.assertIn("budget exhausted", result.reason)

    def test_bad_request_payload_fails_closed(self):
        graph = OperationGraph("bad-request", (
            OperationNode("infer", "g1.forward_chain", {
                "request": CognitiveValue("inference_request", {"not": "typed"})
            }),
        ))
        result = execute_graph(graph, build_core_operation_registry())
        self.assertEqual(result.status, ExecutionStatus.FAILED)
        self.assertIn("InferenceRequest", result.reason)


if __name__ == "__main__":
    unittest.main()

    def test_defensive_security_review_runs_as_a_trusted_non_executing_operation(self):
        source = 'def unsafe(value):\n    return eval(value)\n'
        graph = OperationGraph("security-review", (
            OperationNode("review", "g94.defensive_static_review", {
                "source_artifact": CognitiveValue("source_artifact", {
                    "path": "src/unsafe.py", "language": "python", "source": source,
                }, ("codevault:pending-review-1",)),
            }),
        ))
        budget = ResourceBudget(max_steps=100)
        result = execute_graph(graph, build_core_operation_registry(), budget=budget)
        self.assertEqual(result.status, ExecutionStatus.COMPLETE)
        report = result.outputs["review"].data
        self.assertEqual(report["status"], "findings_present")
        self.assertTrue(any(item["rule_id"] == "PYTHON_DYNAMIC_EVAL"
                            for item in report["findings"]))
        self.assertEqual(result.outputs["review"].provenance, ("codevault:pending-review-1",))
        self.assertGreater(budget.steps_used, 1)

