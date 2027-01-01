"""G76: prove imported cognitive state supports offline held-out execution.

The qualification path uses only an imported portable state file and an
explicit local operation registry. It has no provider client, network access,
dataset cursor, or source-code execution path.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from .core import GaifiaError, ResourceBudget, stable_digest
from .g35_operation_runtime import (
    ExecutionResult, ExecutionStatus, OperationRegistry, execute_graph,
)
from .native_planning import derive_typed_bindings, synthesize_plan_candidates
from .persistent_store import PersistentCognitiveStore
from .portable_state import import_portable_state


@dataclass(frozen=True, slots=True)
class OfflineQualificationResult:
    status: str
    restored_records: int
    candidate_count: int
    execution_status: str
    output_digest: str | None
    trace_digest: str | None
    report_digest: str


def qualify_imported_state_offline(
    *, package_path: str | Path, destination_store: PersistentCognitiveStore,
    registry: OperationRegistry, task_family: str,
    expected_output_kind: str, max_package_bytes: int = 100 * 1024 * 1024,
    budget: ResourceBudget | None = None,
) -> OfflineQualificationResult:
    if not isinstance(registry, OperationRegistry):
        raise GaifiaError("offline qualification requires an explicit local registry")
    if not isinstance(task_family, str) or not task_family.strip():
        raise GaifiaError("task family is required")
    if not isinstance(expected_output_kind, str) or not expected_output_kind.strip():
        raise GaifiaError("expected output kind is required")
    imported = import_portable_state(
        destination_store, package_path, allow_replace=False,
        max_bytes=max_package_bytes,
    )
    bindings = derive_typed_bindings(destination_store)
    candidates = synthesize_plan_candidates(registry, task_family, bindings)
    if not candidates:
        body = {
            "status": "no_plan", "restored_records": imported["record_count"],
            "candidate_count": 0, "execution_status": "not_run",
        }
        return OfflineQualificationResult(
            "no_plan", imported["record_count"], 0, "not_run", None, None,
            stable_digest(body),
        )
    candidate = candidates[0]
    result = execute_graph(
        candidate.graph, registry, budget=budget or ResourceBudget(),
    )
    final = result.outputs.get(candidate.graph.nodes[-1].node_id)
    valid = result.status is ExecutionStatus.COMPLETED and final is not None and final.kind == expected_output_kind
    body = {
        "status": "passed" if valid else "failed",
        "restored_records": imported["record_count"],
        "candidate_count": len(candidates),
        "execution_status": result.status.value,
        "output_digest": stable_digest(final) if final is not None else None,
        "trace_digest": result.trace_digest,
    }
    return OfflineQualificationResult(
        "passed" if valid else "failed", imported["record_count"],
        len(candidates), result.status.value,
        body["output_digest"], result.trace_digest, stable_digest(body),
    )


__all__ = ["OfflineQualificationResult", "qualify_imported_state_offline"]
