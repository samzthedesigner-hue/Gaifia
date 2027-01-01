"""G37: intent-gated control, shared execution and persistent episodic memory."""
import tempfile
import unittest
from pathlib import Path
from gaifia.core import Atom, GaifiaError, ResourceBudget, Term, TermKind
from gaifia.g34_intent_frame import (
    IntentCandidate, IntentResolution, PermissionScope, ResolutionStatus,
    SpeechAct, TaskFamily, TaskIntentFrame,
)
from gaifia.g35_operation_runtime import (
    CognitiveValue, OperationEffect, OperationGraph, OperationNode,
    OperationRegistry, OperationSpec, OutputRef,
)
from gaifia.operation_catalog import InferenceRequest, build_core_operation_registry
from gaifia.cognitive_controller import CognitiveController, ControlStatus
from gaifia.memory_consolidation import ConsolidationStatus, MemoryConsolidator
from gaifia.persistent_store import PersistentCognitiveStore
from gaifia.reasoning import Rule

def resolved(family=TaskFamily.INVESTIGATE, speech=SpeechAct.QUESTION):
    candidate = IntentCandidate("candidate-1", speech, family,
        "derive the implied path relation", confidence=0.95,
        confidence_basis="test fixture",
        permission=PermissionScope.EXTERNAL_SIDE_EFFECT)
    frame = TaskIntentFrame("a" * 64, candidate, (), PermissionScope.NONE, False)
    return IntentResolution(ResolutionStatus.RESOLVED, frame, "resolved")

def inference_graph(operation="g1.forward_chain"):
    a, b, c = (Term(x) for x in ("a", "b", "c"))
    x, y, z = (Term(n, TermKind.VARIABLE) for n in ("X", "Y", "Z"))
    request = InferenceRequest((Atom("edge", (a,b)), Atom("edge", (b,c))),
        (Rule("two-hop", Atom("path", (x,z)),
              (Atom("edge", (x,y)), Atom("edge", (y,z)))),))
    return OperationGraph("derive-path", (OperationNode("infer", operation, {
        "request": CognitiveValue("inference_request", request, ("episode:source",))
    }),))

class CognitiveControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "memory.json"
        self.store = PersistentCognitiveStore(self.path)
        self.controller = CognitiveController(self.store, build_core_operation_registry())

    def test_resolved_intent_executes_and_persists_episode(self):
        result = self.controller.run("derive-1", resolved(), inference_graph(),
                                     budget=ResourceBudget(max_steps=1000))
        self.assertEqual(result.status, ControlStatus.EXECUTED)
        self.assertTrue(any(f.predicate == "path" for f in result.execution.outputs["infer"].data.facts))
        stored = PersistentCognitiveStore(self.path).get("episode:derive-1")
        self.assertEqual(stored.kind, "cognitive_episode")
        self.assertEqual(stored.payload["status"], "executed")
        self.assertEqual(stored.payload["execution"]["trace_digest"], result.execution.trace_digest)

    def test_ambiguous_intent_never_executes(self):
        resolution = IntentResolution(ResolutionStatus.NEEDS_CLARIFICATION, None, "two readings")
        result = self.controller.run("ambiguous", resolution, inference_graph())
        self.assertEqual(result.status, ControlStatus.NEEDS_CLARIFICATION)
        self.assertIsNone(result.execution)
        self.assertIsNotNone(self.store.get("episode:ambiguous"))

    def test_abstention_is_remembered_without_execution(self):
        resolution = IntentResolution(ResolutionStatus.ABSTAINED, None, "weak evidence")
        result = self.controller.run("unknown", resolution, inference_graph())
        self.assertEqual(result.status, ControlStatus.ABSTAINED)
        self.assertIsNone(result.execution)

    def test_action_task_blocked_even_if_candidate_claims_permission(self):
        result = self.controller.run("act", resolved(TaskFamily.ACT), inference_graph())
        self.assertEqual(result.status, ControlStatus.BLOCKED)
        self.assertIsNone(result.execution)

    def test_quoted_content_does_not_trigger_execution(self):
        result = self.controller.run("quoted", resolved(speech=SpeechAct.QUOTED_CONTENT), inference_graph())
        self.assertEqual(result.status, ControlStatus.BLOCKED)
        self.assertIsNone(result.execution)

    def test_statement_does_not_trigger_execution(self):
        result = self.controller.run("statement", resolved(speech=SpeechAct.STATEMENT), inference_graph())
        self.assertEqual(result.status, ControlStatus.BLOCKED)

    def test_external_effect_blocked_by_controller(self):
        registry, called = OperationRegistry(), []
        registry.register(OperationSpec("external.send", "1", "external", {}, "done",
            effect=OperationEffect.EXTERNAL),
            lambda values, budget: called.append(True) or CognitiveValue("done", True))
        controller = CognitiveController(self.store, registry)
        graph = OperationGraph("external", (OperationNode("send", "external.send", {}),))
        result = controller.run("external", resolved(), graph)
        self.assertEqual(result.status, ControlStatus.BLOCKED)
        self.assertEqual(called, [])

    def test_missing_plan_abstains(self):
        result = self.controller.run("no-plan", resolved(), None)
        self.assertEqual(result.status, ControlStatus.ABSTAINED)
        self.assertIn("no trusted operation graph", result.reason)

    def test_graph_node_limit_defers(self):
        registry = OperationRegistry()
        registry.register(OperationSpec("first", "1", "test", {}, "integer"),
                          lambda _, budget: CognitiveValue("integer", 1))
        registry.register(OperationSpec("second", "1", "test", {"x":"integer"}, "integer"),
                          lambda v, budget: CognitiveValue("integer", v["x"].data + 1))
        controller = CognitiveController(self.store, registry, max_graph_nodes=1)
        graph = OperationGraph("large", (
            OperationNode("a", "first", {}),
            OperationNode("b", "second", {"x": OutputRef("a")})))
        result = controller.run("large", resolved(), graph)
        self.assertEqual(result.status, ControlStatus.DEFERRED)

    def test_replay_is_idempotent(self):
        graph = inference_graph()
        first = self.controller.run("same", resolved(), graph)
        second = self.controller.run("same", resolved(), graph)
        self.assertEqual(first.status, ControlStatus.EXECUTED)
        self.assertEqual(second.status, ControlStatus.REPLAYED)
        self.assertIsNone(second.execution)

    def test_task_id_collision_rejected(self):
        self.controller.run("collision", resolved(), inference_graph())
        with self.assertRaisesRegex(GaifiaError, "different cognitive episode"):
            self.controller.run("collision", resolved(), inference_graph("g2.semi_naive"))

    def test_episode_memory_reopens_and_filters(self):
        self.controller.run("remember", resolved(), inference_graph())
        reopened = PersistentCognitiveStore(self.path)
        controller = CognitiveController(reopened, build_core_operation_registry())
        rows = controller.recall_episodes(task_family=TaskFamily.INVESTIGATE)
        self.assertEqual([r.record_id for r in rows], ["episode:remember"])
        self.assertEqual(controller.recall_episodes(task_family=TaskFamily.COMPUTE), ())

    def test_budget_deferral_is_persisted(self):
        result = self.controller.run("budget", resolved(), inference_graph(),
                                     budget=ResourceBudget(max_steps=0))
        self.assertEqual(result.status, ControlStatus.DEFERRED)
        self.assertEqual(self.store.get("episode:budget").payload["status"], "deferred")

    def test_partial_domain_result_is_not_reported_as_task_success(self):
        # G35 dispatch itself completes, but G1 returns an incomplete closure
        # after the shared budget is exhausted inside its handler.
        budget = ResourceBudget(max_steps=1)
        result = self.controller.run("partial", resolved(), inference_graph(),
                                     budget=budget)
        self.assertEqual(result.execution.status.value, "complete")
        self.assertFalse(result.execution.outputs["infer"].data.complete)
        self.assertEqual(result.status, ControlStatus.DEFERRED)
        self.assertEqual(self.store.get("episode:partial").payload["status"], "deferred")

    def test_g39_consolidates_actual_controller_episode_records(self):
        for task_id in ("episode-a", "episode-b", "episode-c"):
            result = self.controller.run(task_id, resolved(), inference_graph(),
                                         budget=ResourceBudget(max_steps=1000))
            self.assertEqual(result.status, ControlStatus.EXECUTED)
        results = MemoryConsolidator(self.store).consolidate()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].status, ConsolidationStatus.PROPOSED)
        candidate = self.store.get(results[0].record_id)
        self.assertEqual(len(candidate.dependencies), 3)
        self.assertEqual(candidate.payload["promotion"], "not_authorized")

    def test_actual_budget_usage_is_saved_with_episode(self):
        result = self.controller.run("costed", resolved(), inference_graph(),
                                     budget=ResourceBudget(max_steps=1000))
        payload = self.store.get("episode:costed").payload
        self.assertGreater(payload["budget"]["usage"]["steps"], 0)
        self.assertEqual(payload["budget"]["limits"]["steps"], 1000)
        self.assertEqual(result.status, ControlStatus.EXECUTED)


    def test_native_autonomous_planner_builds_and_executes_typed_plan(self):
        value = inference_graph().nodes[0].inputs["request"]
        resources = {
            "relational-context": {
                "cognitive_value": {"kind": value.kind, "data": value.data},
            }
        }
        result = self.controller.run_autonomous(
            "native-plan", resolved(), resources=resources,
            budget=ResourceBudget(max_steps=1000),
        )
        self.assertEqual(result.status, ControlStatus.EXECUTED)
        self.assertTrue(any(
            fact.predicate == "path"
            for fact in result.execution.outputs["n1"].data.facts
        ))
        episode = self.store.get("episode:native-plan")
        self.assertEqual(episode.payload["planner"]["status"], "selected")
        self.assertIsNotNone(episode.payload["planner"]["selected_plan_id"])

    def test_native_planner_abstains_when_no_typed_bindings_exist(self):
        result = self.controller.run_autonomous("no-native-binding", resolved())
        self.assertEqual(result.status, ControlStatus.ABSTAINED)
        self.assertIn("native planner", result.reason)
        self.assertEqual(
            self.store.get("episode:no-native-binding").payload["planner"]["status"],
            "no_feasible_plan",
        )

    def test_native_planner_never_selects_external_effects(self):
        registry, called = OperationRegistry(), []
        registry.register(
            OperationSpec(
                "external.investigate", "1", "relational_inference",
                {"request": "inference_request"}, "inference_summary",
                effect=OperationEffect.EXTERNAL,
            ),
            lambda values, budget: called.append(True) or CognitiveValue("inference_summary", {}),
        )
        controller = CognitiveController(self.store, registry)
        value = inference_graph().nodes[0].inputs["request"]
        resources = {"resource": {"cognitive_value": {"kind": value.kind, "data": value.data}}}
        result = controller.run_autonomous("native-external", resolved(), resources=resources)
        self.assertEqual(result.status, ControlStatus.ABSTAINED)
        self.assertEqual(called, [])

    def test_native_autonomous_plan_replay_is_idempotent(self):
        value = inference_graph().nodes[0].inputs["request"]
        resources = {"resource": {"cognitive_value": {"kind": value.kind, "data": value.data}}}
        first = self.controller.run_autonomous("native-replay", resolved(), resources=resources)
        second = self.controller.run_autonomous("native-replay", resolved(), resources=resources)
        self.assertEqual(first.status, ControlStatus.EXECUTED)
        self.assertEqual(second.status, ControlStatus.REPLAYED)

if __name__ == "__main__":
    unittest.main()
