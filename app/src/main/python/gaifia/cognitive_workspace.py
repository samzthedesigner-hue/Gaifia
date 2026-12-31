"""G38: bounded, persistent working memory for active cognitive tasks.

Working memory is a versioned task workspace, not a second knowledge store.
Every transition is an immutable, provenance-bearing snapshot. It tracks goals,
subgoals, assumptions, intermediate results and unresolved questions. It does
not infer intent, invent plans, or promote unverified beliefs into knowledge.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from .core import CognitiveRecord, GaifiaError, Provenance, stable_digest
from .persistent_store import PersistentCognitiveStore


class ItemStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    COMPLETE = "complete"
    BLOCKED = "blocked"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class GoalItem:
    item_id: str
    description: str
    status: ItemStatus = ItemStatus.PENDING
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Assumption:
    assumption_id: str
    statement: str
    evidence_refs: tuple[str, ...] = ()
    confidence: float = 0.0
    challenged: bool = False


@dataclass(frozen=True, slots=True)
class Intermediate:
    result_id: str
    kind: str
    value: Any
    source_operation: str
    evidence_refs: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Workspace:
    task_id: str
    revision: int
    goal: str
    goals: tuple[GoalItem, ...]
    assumptions: tuple[Assumption, ...]
    intermediates: tuple[Intermediate, ...]
    open_questions: tuple[str, ...]
    status: str


def _encode(workspace: Workspace) -> dict:
    return {
        "schema": 1, "task_id": workspace.task_id,
        "revision": workspace.revision, "goal": workspace.goal,
        "goals": [{"item_id": x.item_id, "description": x.description,
                   "status": x.status.value, "depends_on": list(x.depends_on)}
                  for x in workspace.goals],
        "assumptions": [{"assumption_id": x.assumption_id,
                         "statement": x.statement,
                         "evidence_refs": list(x.evidence_refs),
                         "confidence": x.confidence,
                         "challenged": x.challenged}
                        for x in workspace.assumptions],
        "intermediates": [{"result_id": x.result_id, "kind": x.kind,
                           "value": x.value, "source_operation": x.source_operation,
                           "evidence_refs": list(x.evidence_refs)}
                          for x in workspace.intermediates],
        "open_questions": list(workspace.open_questions),
        "status": workspace.status,
    }


def _decode(payload: dict) -> Workspace:
    try:
        if payload.get("schema") != 1:
            raise GaifiaError("unsupported workspace schema")
        return Workspace(
            task_id=payload["task_id"], revision=payload["revision"],
            goal=payload["goal"],
            goals=tuple(GoalItem(x["item_id"], x["description"],
                                 ItemStatus(x["status"]), tuple(x["depends_on"]))
                        for x in payload["goals"]),
            assumptions=tuple(Assumption(x["assumption_id"], x["statement"],
                                         tuple(x["evidence_refs"]), x["confidence"],
                                         x["challenged"])
                              for x in payload["assumptions"]),
            intermediates=tuple(Intermediate(x["result_id"], x["kind"], x["value"],
                                             x["source_operation"], tuple(x["evidence_refs"]))
                                for x in payload["intermediates"]),
            open_questions=tuple(payload["open_questions"]), status=payload["status"])
    except (KeyError, TypeError, ValueError) as exc:
        raise GaifiaError(f"invalid workspace snapshot: {exc}") from exc


class CognitiveWorkspace:
    """Append-only working memory backed by the shared persistent cognitive store."""

    def __init__(self, store: PersistentCognitiveStore, *, max_items: int = 256):
        if max_items < 1:
            raise GaifiaError("max_items must be positive")
        self.store, self.max_items = store, max_items

    def _records(self, task_id: str) -> list[CognitiveRecord]:
        prefix = f"workspace:{task_id}:"
        return sorted((r for r in self.store.records()
                       if r.kind == "working_memory" and r.record_id.startswith(prefix)),
                      key=lambda r: r.payload["revision"])

    def current(self, task_id: str) -> Workspace | None:
        rows = self._records(task_id)
        return _decode(rows[-1].payload) if rows else None

    def _commit(self, old: Workspace | None, new: Workspace) -> Workspace:
        if old is not None and new.revision != old.revision + 1:
            raise GaifiaError("workspace revision must advance exactly once")
        if old is None and new.revision != 1:
            raise GaifiaError("initial workspace revision must be one")
        payload = _encode(new)
        record_id = f"workspace:{new.task_id}:{new.revision:08d}"
        dependencies = (f"workspace:{new.task_id}:{old.revision:08d}",) if old else ()
        self.store.add(CognitiveRecord(
            record_id=record_id, kind="working_memory", payload=payload,
            provenance=Provenance(new.task_id, "cognitive_workspace", revision="1"),
            dependencies=dependencies))
        return new

    def create(self, task_id: str, goal: str) -> Workspace:
        if not task_id.strip() or not goal.strip():
            raise GaifiaError("task_id and goal must be non-empty")
        if self.current(task_id) is not None:
            raise GaifiaError("workspace already exists for task")
        return self._commit(None, Workspace(task_id, 1, goal, (), (), (), (), "active"))

    def update(self, task_id: str, *, expected_revision: int,
               goals: tuple[GoalItem, ...] | None = None,
               assumptions: tuple[Assumption, ...] | None = None,
               intermediates: tuple[Intermediate, ...] | None = None,
               open_questions: tuple[str, ...] | None = None) -> Workspace:
        old = self.current(task_id)
        if old is None:
            raise GaifiaError("workspace does not exist")
        if old.status != "active":
            raise GaifiaError("closed workspace cannot be modified")
        if old.revision != expected_revision:
            raise GaifiaError("stale workspace revision")
        new = Workspace(task_id, old.revision + 1, old.goal,
                        old.goals if goals is None else tuple(goals),
                        old.assumptions if assumptions is None else tuple(assumptions),
                        old.intermediates if intermediates is None else tuple(intermediates),
                        old.open_questions if open_questions is None else tuple(open_questions),
                        "active")
        self._validate(new)
        return self._commit(old, new)

    def close(self, task_id: str, *, expected_revision: int) -> Workspace:
        old = self.current(task_id)
        if old is None:
            raise GaifiaError("workspace does not exist")
        if old.revision != expected_revision:
            raise GaifiaError("stale workspace revision")
        if old.open_questions or any(x.challenged for x in old.assumptions):
            raise GaifiaError("cannot close with unresolved questions or challenged assumptions")
        if any(x.status not in {ItemStatus.COMPLETE, ItemStatus.REJECTED} for x in old.goals):
            raise GaifiaError("cannot close while goals remain unresolved")
        new = Workspace(old.task_id, old.revision + 1, old.goal, old.goals,
                        old.assumptions, old.intermediates, old.open_questions, "closed")
        return self._commit(old, new)

    def _validate(self, workspace: Workspace) -> None:
        collections = [
            [x.item_id for x in workspace.goals],
            [x.assumption_id for x in workspace.assumptions],
            [x.result_id for x in workspace.intermediates],
        ]
        if any(len(x) != len(set(x)) for x in collections):
            raise GaifiaError("workspace item IDs must be unique within each collection")
        total = sum(map(len, collections)) + len(workspace.open_questions)
        if total > self.max_items:
            raise GaifiaError("workspace item limit exceeded")
        goal_ids = set(collections[0])
        for item in workspace.goals:
            if not item.item_id or not item.description.strip():
                raise GaifiaError("goal ID and description must be non-empty")
            if item.item_id in item.depends_on or not set(item.depends_on) <= goal_ids:
                raise GaifiaError("goal dependency is missing or self-referential")
        # Acyclic dependency graph; reject cycles before committing memory.
        visiting, visited = set(), set()
        by_id = {x.item_id: x for x in workspace.goals}
        def visit(item_id: str) -> None:
            if item_id in visiting:
                raise GaifiaError("goal dependency cycle detected")
            if item_id in visited:
                return
            visiting.add(item_id)
            for dep in by_id[item_id].depends_on:
                visit(dep)
            visiting.remove(item_id)
            visited.add(item_id)
        for item_id in by_id:
            visit(item_id)
        for item in workspace.assumptions:
            if not item.assumption_id or not item.statement.strip() or not 0 <= item.confidence <= 1:
                raise GaifiaError("invalid assumption or confidence")
        for item in workspace.intermediates:
            if not item.result_id or not item.kind or not item.source_operation:
                raise GaifiaError("intermediate result requires ID, kind and source operation")
            stable_digest(item.value)  # enforce deterministic serializable content


__all__ = ["Assumption", "CognitiveWorkspace", "GoalItem", "Intermediate",
           "ItemStatus", "Workspace"]
