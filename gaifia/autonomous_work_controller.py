"""Long-horizon, checkpointed autonomous work over Gaifia's shared cognition.

This is an orchestration layer, not an external agent model. It advances typed
subgoals, delegates execution to the unified runtime, evaluates evidence and
uncertainty, and commits progress only at durable subgoal boundaries.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Any, Callable, Mapping

from .core import GaifiaError, stable_digest


def _atomic_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False)
    envelope = {"schema": 1, "payload": value,
                "sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest()}
    fd, temporary = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp",
                                     dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(envelope, stream, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        try:
            directory_fd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _read_checkpoint(path: Path) -> dict[str, Any]:
    try:
        envelope = json.loads(path.read_text(encoding="utf-8"))
        payload = envelope["payload"]
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), allow_nan=False)
        if envelope.get("schema") != 1 or hashlib.sha256(raw.encode("utf-8")).hexdigest() != envelope.get("sha256"):
            raise GaifiaError("autonomous work checkpoint integrity failure")
        return payload
    except GaifiaError:
        raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise GaifiaError("autonomous work checkpoint is unreadable") from exc


@dataclass(frozen=True, slots=True)
class WorkSubgoal:
    subgoal_id: str
    description: str
    task_family: str
    dependencies: tuple[str, ...] = ()
    success_conditions: tuple[str, ...] = ()
    evidence_requirements: tuple[str, ...] = ()
    allowed_operations: tuple[str, ...] = ()
    max_attempts: int = 2

    def __post_init__(self):
        for name in ("subgoal_id", "description", "task_family"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(f"work subgoal {name} is required")
        for name in ("dependencies", "success_conditions", "evidence_requirements", "allowed_operations"):
            values = tuple(getattr(self, name))
            if any(not isinstance(value, str) or not value.strip() for value in values):
                raise GaifiaError(f"work subgoal {name} must contain named values")
            if len(set(values)) != len(values):
                raise GaifiaError(f"work subgoal {name} must be unique")
            object.__setattr__(self, name, values)
        if not self.success_conditions or not self.evidence_requirements:
            raise GaifiaError("every subgoal requires explicit success and evidence conditions")
        if isinstance(self.max_attempts, bool) or not isinstance(self.max_attempts, int) or not 1 <= self.max_attempts <= 10:
            raise GaifiaError("subgoal attempt budget must be in 1..10")


@dataclass(frozen=True, slots=True)
class AutonomousWorkPlan:
    plan_id: str
    goal: str
    domain: str
    subgoals: tuple[WorkSubgoal, ...]
    source_revision: str
    max_total_attempts: int = 64

    def __post_init__(self):
        for name in ("plan_id", "goal", "domain", "source_revision"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(f"autonomous work {name} is required")
        rows = tuple(self.subgoals)
        if not rows or len(rows) > 256 or any(not isinstance(row, WorkSubgoal) for row in rows):
            raise GaifiaError("autonomous work plan requires 1..256 typed subgoals")
        ids = [row.subgoal_id for row in rows]
        if len(set(ids)) != len(ids):
            raise GaifiaError("autonomous work subgoal IDs must be unique")
        seen = set()
        for row in rows:
            if any(dependency not in seen for dependency in row.dependencies):
                raise GaifiaError("work plan dependencies must refer to earlier subgoals")
            seen.add(row.subgoal_id)
        if isinstance(self.max_total_attempts, bool) or not isinstance(self.max_total_attempts, int) or not 1 <= self.max_total_attempts <= 1024:
            raise GaifiaError("work plan total attempt budget must be in 1..1024")
        object.__setattr__(self, "subgoals", rows)

    @property
    def digest(self) -> str:
        return stable_digest({
            "plan_id": self.plan_id, "goal": self.goal, "domain": self.domain,
            "source_revision": self.source_revision,
            "max_total_attempts": self.max_total_attempts,
            "subgoals": [{
                "subgoal_id": row.subgoal_id, "description": row.description,
                "task_family": row.task_family, "dependencies": row.dependencies,
                "success_conditions": row.success_conditions,
                "evidence_requirements": row.evidence_requirements,
                "allowed_operations": row.allowed_operations,
                "max_attempts": row.max_attempts,
            } for row in self.subgoals],
        })


@dataclass(frozen=True, slots=True)
class WorkAssessment:
    passed: bool
    confidence: float
    evidence_refs: tuple[str, ...]
    output_digest: str
    uncertainty: tuple[str, ...] = ()
    reason: str = ""

    def __post_init__(self):
        if type(self.passed) is not bool:
            raise GaifiaError("work assessment passed must be boolean")
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)) or not math.isfinite(self.confidence) or not 0 <= self.confidence <= 1:
            raise GaifiaError("work assessment confidence must be finite in [0,1]")
        evidence = tuple(self.evidence_refs)
        uncertainty = tuple(self.uncertainty)
        if any(not isinstance(value, str) or not value.strip() for value in evidence + uncertainty):
            raise GaifiaError("work assessment evidence and uncertainty entries must be named")
        if len(set(evidence)) != len(evidence):
            raise GaifiaError("work assessment evidence references must be unique")
        if not isinstance(self.output_digest, str) or len(self.output_digest) != 64 or any(ch not in "0123456789abcdef" for ch in self.output_digest):
            raise GaifiaError("work assessment output digest must be SHA-256")
        object.__setattr__(self, "evidence_refs", evidence)
        object.__setattr__(self, "uncertainty", uncertainty)


class AutonomousWorkController:
    """Durable one-controller loop with explicit evaluation and interruption."""

    def __init__(self, plan: AutonomousWorkPlan, checkpoint_path: str | os.PathLike[str],
                 *, minimum_confidence: float = 0.75):
        if not isinstance(plan, AutonomousWorkPlan):
            raise GaifiaError("autonomous work controller requires a typed plan")
        if (isinstance(minimum_confidence, bool) or not isinstance(minimum_confidence, (int, float))
                or not math.isfinite(minimum_confidence) or not 0.5 <= minimum_confidence <= 1):
            raise GaifiaError("minimum confidence must be in [0.5,1]")
        self.plan = plan
        self.path = Path(checkpoint_path)
        self.minimum_confidence = float(minimum_confidence)
        if self.path.exists():
            self.state = _read_checkpoint(self.path)
            if (self.state.get("plan_digest") != plan.digest
                    or self.state.get("plan_id") != plan.plan_id
                    or self.state.get("source_revision") != plan.source_revision):
                raise GaifiaError("autonomous work checkpoint belongs to a different frozen plan")
        else:
            self.state = {
                "plan_id": plan.plan_id, "plan_digest": plan.digest,
                "source_revision": plan.source_revision, "status": "ready",
                "completed": [], "attempts": {}, "results": {}, "events": [],
                "total_attempts": 0, "current_subgoal": None,
            }
            self._save("initialized", {"goal": plan.goal})

    def _save(self, event: str, detail: Mapping[str, Any]) -> None:
        self.state["events"].append({
            "event": event, "at_utc": datetime.now(timezone.utc).isoformat(),
            "detail": dict(detail),
        })
        _atomic_json(self.path, self.state)

    def _next_subgoal(self) -> WorkSubgoal | None:
        completed = set(self.state["completed"])
        for row in self.plan.subgoals:
            if row.subgoal_id in completed:
                continue
            if set(row.dependencies).issubset(completed):
                return row
            if any(dependency in self.state["results"]
                   and self.state["results"][dependency]["status"] in {"failed", "blocked"}
                   for dependency in row.dependencies):
                self.state["results"][row.subgoal_id] = {
                    "status": "blocked", "reason": "a prerequisite subgoal failed",
                    "evidence_refs": [], "attempts": 0,
                }
        return None

    def advance(
        self, executor: Callable[[WorkSubgoal, Mapping[str, Any], int], Mapping[str, Any]],
        evaluator: Callable[[WorkSubgoal, Mapping[str, Any], Mapping[str, Any]], WorkAssessment],
        *, max_subgoals: int = 1, pause_requested: Callable[[], bool] | None = None,
        commit_learning: Callable[[WorkSubgoal, Mapping[str, Any], WorkAssessment], Any] | None = None,
    ) -> dict[str, Any]:
        if not callable(executor) or not callable(evaluator):
            raise GaifiaError("autonomous work requires an executor and independent evaluator")
        if isinstance(max_subgoals, bool) or not isinstance(max_subgoals, int) or not 1 <= max_subgoals <= 32:
            raise GaifiaError("advance budget must be in 1..32 subgoals")
        if pause_requested is not None and not callable(pause_requested):
            raise GaifiaError("pause_requested must be callable")
        if commit_learning is not None and not callable(commit_learning):
            raise GaifiaError("commit_learning must be callable")
        advanced = 0
        self.state["status"] = "running"
        while advanced < max_subgoals:
            if pause_requested is not None and pause_requested():
                self.state["status"] = "paused"
                self._save("paused_at_checkpoint", {"completed": list(self.state["completed"])})
                break
            if self.state["total_attempts"] >= self.plan.max_total_attempts:
                self.state["status"] = "budget_exhausted"
                self._save("attempt_budget_exhausted", {})
                break
            subgoal = self._next_subgoal()
            if subgoal is None:
                if len(self.state["completed"]) == len(self.plan.subgoals):
                    self.state["status"] = "completed"
                elif any(row.get("status") == "blocked" for row in self.state["results"].values()):
                    self.state["status"] = "blocked"
                else:
                    self.state["status"] = "needs_information"
                self._save("campaign_boundary", {"status": self.state["status"]})
                break
            attempt = int(self.state["attempts"].get(subgoal.subgoal_id, 0)) + 1
            if attempt > subgoal.max_attempts:
                self.state["results"][subgoal.subgoal_id] = {
                    "status": "failed", "reason": "subgoal attempt budget exhausted",
                    "evidence_refs": [], "attempts": attempt - 1,
                }
                self._save("subgoal_failed", {"subgoal_id": subgoal.subgoal_id})
                advanced += 1
                continue
            self.state["current_subgoal"] = subgoal.subgoal_id
            self.state["attempts"][subgoal.subgoal_id] = attempt
            self.state["total_attempts"] += 1
            context = {
                "goal": self.plan.goal, "domain": self.plan.domain,
                "completed": list(self.state["completed"]),
                "prior_results": dict(self.state["results"]),
                "source_revision": self.plan.source_revision,
                "allowed_operations": list(subgoal.allowed_operations),
                "success_conditions": list(subgoal.success_conditions),
                "evidence_requirements": list(subgoal.evidence_requirements),
            }
            try:
                execution = executor(subgoal, context, attempt)
                if not isinstance(execution, Mapping):
                    raise GaifiaError("subgoal executor must return a mapping")
                safe_execution = json.loads(json.dumps(
                    dict(execution), ensure_ascii=False, allow_nan=False,
                ))
                assessment = evaluator(subgoal, safe_execution, context)
                if not isinstance(assessment, WorkAssessment):
                    raise GaifiaError("subgoal evaluator must return typed WorkAssessment")
                missing = set(subgoal.evidence_requirements) - set(assessment.evidence_refs)
                passed = assessment.passed and not missing and assessment.confidence >= self.minimum_confidence and not assessment.uncertainty
                if passed and commit_learning is not None:
                    commit_learning(subgoal, safe_execution, assessment)
                result = {
                    "status": "completed" if passed else ("needs_information" if assessment.uncertainty or missing else "failed"),
                    "reason": assessment.reason or (
                        "success conditions and evidence verified" if passed
                        else "evidence, confidence or uncertainty threshold not satisfied"
                    ),
                    "confidence": float(assessment.confidence),
                    "evidence_refs": list(assessment.evidence_refs),
                    "missing_evidence": sorted(missing),
                    "uncertainty": list(assessment.uncertainty),
                    "output_digest": assessment.output_digest,
                    "execution_digest": stable_digest(safe_execution),
                    "attempts": attempt,
                }
            except Exception as exc:
                result = {
                    "status": "failed", "reason": str(exc)[:500],
                    "evidence_refs": [], "uncertainty": ["executor_or_evaluator_error"],
                    "attempts": attempt,
                }
            self.state["results"][subgoal.subgoal_id] = result
            self.state["current_subgoal"] = None
            if result["status"] == "completed":
                self.state["completed"].append(subgoal.subgoal_id)
            self._save("subgoal_" + result["status"], {
                "subgoal_id": subgoal.subgoal_id, "attempt": attempt,
                "confidence": result.get("confidence"),
                "evidence_refs": result.get("evidence_refs", []),
            })
            advanced += 1
            if result["status"] != "completed":
                self.state["status"] = result["status"]
                break
        else:
            self.state["status"] = "running"
            self._save("advance_budget_reached", {"advanced": advanced})
        return {
            "plan_id": self.plan.plan_id, "status": self.state["status"],
            "completed": tuple(self.state["completed"]),
            "total_subgoals": len(self.plan.subgoals),
            "total_attempts": self.state["total_attempts"],
            "current_subgoal": self.state["current_subgoal"],
            "results": dict(self.state["results"]),
            "checkpoint_path": str(self.path),
        }


__all__ = [
    "AutonomousWorkController", "AutonomousWorkPlan",
    "WorkAssessment", "WorkSubgoal",
]
