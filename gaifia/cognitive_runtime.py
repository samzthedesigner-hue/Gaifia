"""Unified orchestration boundary for Gaifia's implemented G35-G53 stack.

One controller coordinates native typed plan synthesis, DACS resource activation,
the shared operation runtime, persistent working memory, episodic consolidation
and proposal-only specialist workers. It composes only registered operations;
optional trusted plan factories may extend, but are not required for, planning.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping
from uuid import uuid4

from .adaptive_planning import AdaptivePlanner, PlanCandidate, PlanDecision
from .cognitive_controller import CognitiveController, CognitiveControlResult, ControlStatus
from .cognitive_workspace import CognitiveWorkspace
from .core import CognitiveRecord, GaifiaError, Provenance, ResourceBudget, stable_digest
from .dacs import (
    ActivationReport,
    ActivationRequirements,
    DemandActivatedSubsystems,
)
from .memory_consolidation import ConsolidationResult, MemoryConsolidator
from .memory_views import SharedCognitiveMemory
from .native_memory import NativeCognitiveMemory
from .g35_operation_runtime import CognitiveValue, OperationGraph, OperationRegistry
from .persistent_store import PersistentCognitiveStore
from .specialist_workers import SequentialSpecialistCoordinator, TaskEnvelope
from .native_planning import derive_typed_bindings, synthesize_plan_candidates
from .native_inquiry import InquiryQuestion, InquiryResult, generate_native_inquiry
from .g72_autonomous_inquiry import AutonomousInquiryReport, run_typed_inquiry_loop


def _meaning_payload(meaning):
    if meaning is None:
        return None
    span = getattr(meaning, "source_span", None)
    condition = getattr(meaning, "condition", None)
    consequence = getattr(meaning, "consequence", None)
    return {
        "construction": meaning.construction,
        "speech_act": getattr(meaning.speech_act, "value", str(meaning.speech_act)),
        "task_family": getattr(meaning.task_family, "value", str(meaning.task_family)),
        "subject": meaning.subject,
        "relation": meaning.relation,
        "object": meaning.object,
        "polarity": meaning.polarity,
        "question_kind": meaning.question_kind,
        "action": meaning.action,
        "target": meaning.target,
        "condition": _meaning_payload(condition),
        "consequence": _meaning_payload(consequence),
        "source_span": ({"start": span.start, "end": span.end} if span else None),
    }


@dataclass(frozen=True, slots=True)
class RuntimeResult:
    task_id: str
    status: str
    reason: str
    activation: ActivationReport | None
    plan: PlanDecision | None
    control: CognitiveControlResult | None
    worker_proposals: Mapping[str, Any] | None
    consolidations: tuple[ConsolidationResult, ...]
    resource_ids: tuple[str, ...]
    residency_before_release: Mapping[str, Any]
    inquiry: InquiryResult | AutonomousInquiryReport | None = None


PlanFactory = Callable[[Mapping[str, Any]], Iterable[PlanCandidate]]


class UnifiedCognitiveRuntime:
    """Single orchestration path over one store, controller and resource budget.

    The native planner composes typed graphs from registered operation contracts
    and admitted bindings. An optional plan factory receives only explicitly
    activated DACS resources and may supply additional trusted G35 graphs.
    Specialist workers can submit
    proposals, but cannot commit durable state; the central controller remains
    the only execution and episode-commit authority.
    """

    VERSION = "1"

    def __init__(
        self,
        store: PersistentCognitiveStore,
        registry: OperationRegistry,
        dacs: DemandActivatedSubsystems,
        *,
        workers: SequentialSpecialistCoordinator | None = None,
        max_graph_nodes: int = 32,
    ):
        self.store = store
        self.registry = registry
        self.dacs = dacs
        self.controller = CognitiveController(store, registry, max_graph_nodes=max_graph_nodes)
        self.planner = AdaptivePlanner(registry, max_nodes=max_graph_nodes, store=store)
        self.workspace = CognitiveWorkspace(store)
        self.memory = SharedCognitiveMemory(store)
        self.native_memory = NativeCognitiveMemory(store)
        self.consolidator = MemoryConsolidator(store)
        self.workers = workers

    def remember(self, text: str, *, source_id: str, source_kind: str,
                 record_id: str | None = None, tags: Iterable[str] = ()):
        """Persist a new memory in Gaifia's native cognitive state."""
        return self.native_memory.learn(
            text, source_id=source_id, source_kind=source_kind,
            record_id=record_id, tags=tags,
        )

    def recall_memory(self, query: str, *, limit: int = 10):
        """Recall directly from Gaifia's local cognitive memory."""
        return self.native_memory.recall(query, limit=limit)

    def unlearn_memory(self, record_id: str):
        """Retract incorrect knowledge and invalidate dependent records."""
        return self.native_memory.unlearn(record_id)

    def relearn_memory(self, record_id: str, corrected_text: str, *,
                       source_id: str, source_kind: str, tags: Iterable[str] = ()):
        """Store a corrected version and preserve the full revision lineage."""
        return self.native_memory.relearn(
            record_id, corrected_text, source_id=source_id,
            source_kind=source_kind, tags=tags,
        )

    def run_text(
        self,
        task_id: str,
        utterance: str,
        *,
        bindings: Mapping[str, Any] | None = None,
        resource_requirements: ActivationRequirements | None = None,
        goal: str | None = None,
        worker_envelope: TaskEnvelope | None = None,
        budget: ResourceBudget | None = None,
        target_output_kind: str | None = None,
        max_active_resources: int = 4,
        max_resource_bytes: int = 8 * 1024 * 1024,
        inquiry_answer_provider: Callable[[InquiryQuestion], CognitiveValue | None] | None = None,
    ) -> RuntimeResult:
        """Interpret a supported controlled-language utterance and run the unified path.

        Unsupported or ambiguous language is preserved as an abstention by the
        frontend; this method does not silently coerce free text into typed data.
        """
        from .language_frontend import parse_controlled_utterance
        parsed = parse_controlled_utterance(utterance)
        inferred_resource_requirements = False
        if parsed.meaning is not None:
            # Synchronize only structured, provenance-bound cognitive resources.
            # Raw memory text remains in the native memory path and is not copied
            # into DACS. Metadata lookup is performed before any payload activation.
            self.dacs.sync_cognitive_store(self.store)
            if resource_requirements is None:
                inferred_requirements = ActivationRequirements(
                    task_families=(parsed.meaning.task_family.value,),
                )
                if self.dacs.find(inferred_requirements):
                    resource_requirements = inferred_requirements
                    inferred_resource_requirements = True
        native_bindings = dict(bindings or {})
        # Recall relevant knowledge directly from Gaifia's own persistent memory.
        # This local path does not call an external database, vector store or RAG service.
        recalled = self.native_memory.recall(utterance, limit=8)
        if recalled:
            memory_values = tuple(
                CognitiveValue(
                    "memory_text",
                    {"text": row.payload["text"], "tags": tuple(row.payload.get("tags", ()))},
                    (row.record_id, row.provenance.source_id),
                )
                for row in recalled
            )
            existing_memory = native_bindings.get("memory_text", ())
            if isinstance(existing_memory, CognitiveValue):
                existing_memory = (existing_memory,)
            else:
                existing_memory = tuple(existing_memory)
            native_bindings["memory_text"] = (*existing_memory, *memory_values)
        if parsed.meaning is not None:
            native_bindings["language_meaning"] = (
                CognitiveValue("language_meaning", _meaning_payload(parsed.meaning),
                               ("controlled_language_parser",)),
            )
        return self.run(
            task_id, parsed.intent, None,
            bindings=native_bindings,
            resource_requirements=resource_requirements,
            goal=goal or utterance,
            worker_envelope=worker_envelope,
            budget=budget,
            target_output_kind=target_output_kind,
            max_active_resources=max_active_resources,
            max_resource_bytes=max_resource_bytes,
            inquiry_answer_provider=inquiry_answer_provider,
            resource_activation_optional=inferred_resource_requirements,
        )

    def _persist_inquiry_history(
        self, task_id: str, task_family: str,
        questions: Iterable[InquiryQuestion],
        accepted_answers: Iterable[Any], status: str,
    ) -> None:
        """Append provenance-bound inquiry outcomes without storing raw answer content."""
        answer_by_id = {answer.question_id: answer.value for answer in accepted_answers}
        workspace = self.workspace.current(task_id)
        dependencies = (() if workspace is None else
                        (f"workspace:{task_id}:{workspace.revision:08d}",))
        for question in tuple(questions):
            value = answer_by_id.get(question.question_id)
            answer_status = "accepted" if value is not None else status
            payload = {
                "task_id": task_id, "task_family": task_family,
                "question_id": question.question_id,
                "question_text": question.text,
                "input_name": question.input_name,
                "expected_kind": question.expected_kind,
                "answer_status": answer_status,
                "accepted_value_digest": stable_digest(value.data) if value is not None else None,
                "answer_provenance": list(value.provenance) if value is not None else [],
            }
            self.store.add(CognitiveRecord(
                "inquiry:" + uuid4().hex, "inquiry_evidence", payload,
                Provenance(task_id, "native_autonomous_inquiry", revision="1"),
                dependencies=dependencies,
            ))

    def run(
        self,
        task_id: str,
        resolution,
        plan_candidates: Iterable[PlanCandidate] | PlanFactory | None = None,
        *,
        bindings: Mapping[str, Any] | None = None,
        resource_requirements: ActivationRequirements | None = None,
        goal: str | None = None,
        worker_envelope: TaskEnvelope | None = None,
        budget: ResourceBudget | None = None,
        target_output_kind: str | None = None,
        max_active_resources: int = 4,
        max_resource_bytes: int = 8 * 1024 * 1024,
        inquiry_answer_provider: Callable[[InquiryQuestion], CognitiveValue | None] | None = None,
        resource_activation_optional: bool = False,
    ) -> RuntimeResult:
        if inquiry_answer_provider is not None and not callable(inquiry_answer_provider):
            raise GaifiaError("inquiry answer provider must be callable")
        if not isinstance(resource_activation_optional, bool):
            raise GaifiaError("resource_activation_optional must be boolean")
        if not isinstance(task_id, str) or not task_id.strip():
            raise GaifiaError("runtime task ID is required")
        active_budget = budget or ResourceBudget()
        activation = None
        decision = None
        control = None
        worker_result = None
        consolidations: tuple[ConsolidationResult, ...] = ()
        active_resources: dict[str, Any] = {}
        residency = {}
        inquiry = None
        self.dacs.begin_task(task_id)
        try:
            if goal:
                existing = self.workspace.current(task_id)
                if existing is None:
                    self.workspace.create(task_id, goal)
                elif existing.goal != goal:
                    raise GaifiaError("task ID already has a different persistent workspace goal")

            if resource_requirements is not None:
                activation = self.dacs.activate(
                    task_id, resource_requirements,
                    max_resources=max_active_resources,
                    max_bytes=max_resource_bytes,
                )
                if activation.status != "complete":
                    if not resource_activation_optional:
                        residency = self.dacs.stats()
                        return RuntimeResult(
                            task_id, "deferred_resources", activation.reason, activation,
                            None, None, None, (), activation.loaded_ids, residency,
                        )
                    # Automatically indexed records remain available from the
                    # authoritative store; a cache-budget miss must not hide them.
                else:
                    for resource_id in activation.loaded_ids:
                        active_resources[resource_id] = self.dacs.load(resource_id)

            task_family = None
            if resolution.frame is not None:
                task_family = resolution.frame.selected.task_family.value
            dacs_record_ids = {
                payload.get("record_id") for payload in active_resources.values()
                if isinstance(payload, Mapping)
                and isinstance(payload.get("record_id"), str)
            }
            native_bindings = derive_typed_bindings(
                self.store, active_resources, exclude_record_ids=dacs_record_ids,
            )
            if bindings is not None:
                if not isinstance(bindings, Mapping):
                    raise GaifiaError("typed task bindings must be a mapping")
                for kind, values in bindings.items():
                    if not isinstance(kind, str) or not kind.strip():
                        raise GaifiaError("typed binding kinds must be non-empty strings")
                    if isinstance(values, CognitiveValue):
                        values = (values,)
                    else:
                        values = tuple(values)
                    native_bindings[kind] = (*native_bindings.get(kind, ()), *values)
            if plan_candidates is None:
                candidates = (synthesize_plan_candidates(
                    self.registry, task_family, native_bindings,
                    max_nodes=min(self.controller.max_graph_nodes, 16),
                ) if task_family else ())
            else:
                candidates = (plan_candidates(active_resources)
                              if callable(plan_candidates) else plan_candidates)
            candidates = tuple(candidates)

            if worker_envelope is not None:
                if self.workers is None:
                    raise GaifiaError("worker envelope supplied but no specialist coordinator is configured")
                worker_result = self.workers.execute(worker_envelope, budget=active_budget)

            decision = self.planner.select(
                candidates, budget=active_budget,
                target_output_kind=target_output_kind,
            )
            graph: OperationGraph | None = (
                decision.selected.graph if decision.selected is not None else None
            )
            if graph is None and task_family:
                if inquiry_answer_provider is not None:
                    inquiry = run_typed_inquiry_loop(
                        self.registry, task_family, native_bindings,
                        inquiry_answer_provider, max_questions=8,
                    )
                    questions = (() if inquiry.status == "ready" else
                                 tuple(question.text for question in inquiry.questions_asked))
                    workspace = self.workspace.current(task_id)
                    if workspace is not None and workspace.open_questions != questions:
                        self.workspace.update(task_id, expected_revision=workspace.revision,
                                              open_questions=questions)
                    self._persist_inquiry_history(
                        task_id, task_family, inquiry.questions_asked,
                        inquiry.answers_accepted, inquiry.status,
                    )
                    if inquiry.status == "ready":
                        native_bindings = dict(inquiry.bindings)
                        candidates = synthesize_plan_candidates(
                            self.registry, task_family, native_bindings,
                            max_nodes=min(self.controller.max_graph_nodes, 16),
                        )
                        decision = self.planner.select(
                            candidates, budget=active_budget,
                            target_output_kind=target_output_kind,
                        )
                        graph = (decision.selected.graph
                                 if decision.selected is not None else None)
                        if graph is None:
                            residency = self.dacs.stats()
                            return RuntimeResult(
                                task_id, "abstained",
                                "typed inquiry completed but no safe native plan could be synthesized",
                                activation, decision, None, worker_result, (),
                                tuple(sorted(active_resources)), residency, inquiry,
                            )
                    else:
                        residency = self.dacs.stats()
                        status = ("abstained" if inquiry.status == "unsupported"
                                  else "needs_information")
                        return RuntimeResult(
                            task_id, status, inquiry.stop_reason, activation, decision, None,
                            worker_result, (), tuple(sorted(active_resources)), residency, inquiry,
                        )
                else:
                    inquiry = generate_native_inquiry(self.registry, task_family, native_bindings)
                    workspace = self.workspace.current(task_id)
                    if workspace is not None and inquiry.status == "needs_information":
                        questions = tuple(question.text for question in inquiry.questions)
                        if workspace.open_questions != questions:
                            self.workspace.update(task_id, expected_revision=workspace.revision,
                                                  open_questions=questions)
                    if inquiry.status == "needs_information":
                        self._persist_inquiry_history(
                            task_id, task_family, inquiry.questions, (), "awaiting_user",
                        )
                    residency = self.dacs.stats()
                    status = "needs_information" if inquiry.status == "needs_information" else "abstained"
                    return RuntimeResult(
                        task_id, status, inquiry.reason, activation, decision, None,
                        worker_result, (), tuple(sorted(active_resources)), residency, inquiry,
                    )
            control = self.controller.run(
                task_id, resolution, graph, budget=active_budget,
            )
            if control.status is ControlStatus.EXECUTED:
                current_workspace = self.workspace.current(task_id)
                if current_workspace is not None and current_workspace.open_questions:
                    self.workspace.update(
                        task_id, expected_revision=current_workspace.revision,
                        open_questions=(),
                    )
                family = None
                if resolution.frame is not None:
                    family = resolution.frame.selected.task_family.value
                consolidations = self.consolidator.consolidate(task_family=family)
            residency = self.dacs.stats()
            return RuntimeResult(
                task_id, control.status.value, control.reason, activation, decision,
                control, worker_result, consolidations,
                tuple(sorted(active_resources)), residency, inquiry,
            )
        finally:
            self.dacs.end_task()


    def run_autonomous_work(
        self, plan, checkpoint_path: str, evaluator: Callable,
        *, bindings_by_subgoal: Mapping[str, Mapping[str, Any]] | None = None,
        budget: ResourceBudget | None = None, max_subgoals: int = 1,
        pause_requested: Callable[[], bool] | None = None,
        minimum_confidence: float = 0.75,
    ) -> dict[str, Any]:
        """Run a durable multi-step task through this same unified cognitive runtime.

        The evaluator is independent of the executor. A subgoal enters shared
        memory only after its evidence, confidence and uncertainty checks pass.
        """
        from .autonomous_work_controller import (
            AutonomousWorkController, AutonomousWorkPlan, WorkAssessment,
        )
        if not isinstance(plan, AutonomousWorkPlan) or not callable(evaluator):
            raise GaifiaError("long-horizon execution requires a typed plan and independent evaluator")
        if bindings_by_subgoal is not None and not isinstance(bindings_by_subgoal, Mapping):
            raise GaifiaError("subgoal bindings must be a mapping")
        binding_map = dict(bindings_by_subgoal or {})
        if any(not isinstance(key, str) or not isinstance(value, Mapping)
               for key, value in binding_map.items()):
            raise GaifiaError("each subgoal binding set must be a named mapping")
        active_budget = budget or ResourceBudget()
        controller = AutonomousWorkController(
            plan, checkpoint_path, minimum_confidence=minimum_confidence,
        )

        def execute_subgoal(subgoal, context, attempt):
            task_id = f"{plan.plan_id}:{subgoal.subgoal_id}:{attempt}"
            evidence_refs = []
            for result in context.get("prior_results", {}).values():
                if isinstance(result, Mapping):
                    evidence_refs.extend(result.get("evidence_refs", ()))
            envelope = TaskEnvelope(
                task_id=task_id, goal=subgoal.description, domain=plan.domain,
                context_refs=tuple(dict.fromkeys(evidence_refs)),
                allowed_operations=subgoal.allowed_operations,
                success_conditions=subgoal.success_conditions,
                worker_budget={
                    "steps": max(0, active_budget.max_steps - active_budget.steps_used),
                    "candidates": max(0, active_budget.max_candidates - active_budget.candidates_used),
                    "records": max(0, active_budget.max_records - active_budget.records_used),
                },
            )
            runtime_result = self.run_text(
                task_id, subgoal.description,
                bindings=binding_map.get(subgoal.subgoal_id, {}),
                goal=subgoal.description, worker_envelope=envelope,
                budget=active_budget,
            )
            plan_status = getattr(getattr(runtime_result.plan, "status", None), "value", None)
            control_status = getattr(getattr(runtime_result.control, "status", None), "value", None)
            inquiry_status = getattr(getattr(runtime_result.inquiry, "status", None), "value", None)
            return {
                "task_id": runtime_result.task_id,
                "runtime_status": runtime_result.status,
                "reason": runtime_result.reason,
                "plan_status": plan_status,
                "control_status": control_status,
                "inquiry_status": inquiry_status,
                "resource_ids": list(runtime_result.resource_ids),
                "worker_proposals": sorted((runtime_result.worker_proposals or {}).keys()),
                "subgoal_id": subgoal.subgoal_id,
                "attempt": attempt,
            }

        def commit_learning(subgoal, execution, assessment: WorkAssessment):
            payload = {
                "plan_id": plan.plan_id, "plan_digest": plan.digest,
                "source_revision": plan.source_revision,
                "subgoal_id": subgoal.subgoal_id,
                "task_family": subgoal.task_family,
                "description": subgoal.description,
                "success_conditions": list(subgoal.success_conditions),
                "evidence_refs": list(assessment.evidence_refs),
                "confidence": float(assessment.confidence),
                "output_digest": assessment.output_digest,
                "execution_digest": stable_digest(execution),
                "validated": True,
            }
            record_id = "autonomous-work-outcome:" + stable_digest(payload)
            record = CognitiveRecord(
                record_id, "validated_autonomous_work_outcome", payload,
                Provenance(
                    plan.plan_id, "validated_autonomous_work",
                    revision=plan.source_revision,
                    locator=plan.plan_id + "/" + subgoal.subgoal_id,
                ),
            )
            existing = self.store.get(record_id)
            if existing is None:
                self.store.add(record)
            elif existing != record:
                raise GaifiaError("autonomous work outcome conflicts with existing shared memory")

        return controller.advance(
            execute_subgoal, evaluator, max_subgoals=max_subgoals,
            pause_requested=pause_requested, commit_learning=commit_learning,
        )


__all__ = ["RuntimeResult", "UnifiedCognitiveRuntime"]
