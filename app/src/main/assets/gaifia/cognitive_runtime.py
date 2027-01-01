"""Unified orchestration boundary for Gaifia's implemented G35-G53 stack.

One controller coordinates native typed plan synthesis, DACS resource activation,
the shared operation runtime, persistent working memory, episodic consolidation
and proposal-only specialist workers. It composes only registered operations;
optional trusted plan factories may extend, but are not required for, planning.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping

from .adaptive_planning import AdaptivePlanner, PlanCandidate, PlanDecision
from .cognitive_controller import CognitiveController, CognitiveControlResult, ControlStatus
from .cognitive_workspace import CognitiveWorkspace
from .core import CognitiveRecord, GaifiaError, RecordStatus, ResourceBudget
from .dacs import (
    ActivationReport,
    ActivationRequirements,
    DemandActivatedSubsystems,
)
from .memory_consolidation import ConsolidationResult, MemoryConsolidator
from .memory_views import SharedCognitiveMemory
from .portable_state import (
    DEFAULT_MAX_BYTES, export_portable_state as _export_portable_state,
    import_portable_state as _import_portable_state,
)
from .g35_operation_runtime import CognitiveValue, OperationGraph, OperationRegistry
from .persistent_store import PersistentCognitiveStore
from .specialist_workers import SequentialSpecialistCoordinator, TaskEnvelope
from .native_planning import derive_typed_bindings, synthesize_plan_candidates
from .native_inquiry import InquiryResult, generate_native_inquiry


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
    inquiry: InquiryResult | None = None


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
        self.consolidator = MemoryConsolidator(store)
        self.workers = workers

    def export_portable_state(self, destination, *, max_bytes: int = DEFAULT_MAX_BYTES) -> dict:
        return _export_portable_state(self.store, destination, max_bytes=max_bytes)

    def import_portable_state(
        self, source, *, allow_replace: bool = False, max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> dict:
        return _import_portable_state(
            self.store, source, allow_replace=allow_replace, max_bytes=max_bytes,
        )

    def memory_view(self, name: str, *, status: RecordStatus = RecordStatus.ACTIVE):
        """Read one logical view from the single authoritative cognitive store."""
        return self.memory.view(name, status=status)

    def memory_consistency_report(self) -> dict:
        return self.memory.consistency_report()

    def retract_memory(self, record_id: str):
        return self.memory.retract(record_id)

    def revise_memory(self, record_id: str, replacement: CognitiveRecord):
        return self.memory.revise(record_id, replacement)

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
    ) -> RuntimeResult:
        """Interpret a supported controlled-language utterance and run the unified path.

        Unsupported or ambiguous language is preserved as an abstention by the
        frontend; this method does not silently coerce free text into typed data.
        """
        from .language_frontend import parse_controlled_utterance
        parsed = parse_controlled_utterance(utterance)
        native_bindings = dict(bindings or {})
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
        )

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
    ) -> RuntimeResult:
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
                    residency = self.dacs.stats()
                    return RuntimeResult(
                        task_id, "deferred_resources", activation.reason, activation,
                        None, None, None, (), activation.loaded_ids, residency,
                    )
                for resource_id in activation.loaded_ids:
                    active_resources[resource_id] = self.dacs.load(resource_id)

            task_family = None
            if resolution.frame is not None:
                task_family = resolution.frame.selected.task_family.value
            native_bindings = derive_typed_bindings(self.store, active_resources)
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
                inquiry = generate_native_inquiry(self.registry, task_family, native_bindings)
                workspace = self.workspace.current(task_id)
                if workspace is not None and inquiry.status == "needs_information":
                    questions = tuple(question.text for question in inquiry.questions)
                    if workspace.open_questions != questions:
                        self.workspace.update(task_id, expected_revision=workspace.revision,
                                              open_questions=questions)
                residency = self.dacs.stats()
                status = "needs_information" if inquiry.status == "needs_information" else "abstained"
                control = self.controller.run(
                    task_id, resolution, None, budget=active_budget,
                    planner_decision=decision,
                )
                return RuntimeResult(
                    task_id, status, inquiry.reason, activation, decision, control,
                    worker_result, (), tuple(sorted(active_resources)), residency, inquiry,
                )
            control = self.controller.run(
                task_id, resolution, graph, budget=active_budget,
                planner_decision=decision,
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
                tuple(sorted(active_resources)), residency,
            )
        finally:
            self.dacs.end_task()


__all__ = ["RuntimeResult", "UnifiedCognitiveRuntime"]
