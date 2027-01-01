"""G83: provider-to-D0..D5 curriculum execution boundary.

This is the concrete orchestration seam between the reviewed streamed batch,
typed curriculum construction and G67's transactional staged coordinator.
A caller must supply a curriculum builder backed by real registered learners;
missing D0-D5 runners are rejected. This module never fabricates stage results.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .core import GaifiaError, stable_digest
from .g67_staged_training import STAGE_ORDER
from .provider_training_pipeline import ProviderBatch, prepare_provider_batch, run_developmental_curriculum


@dataclass(frozen=True, slots=True)
class DevelopmentalRunInputs:
    manifest: Any
    stage_runners: Mapping[Any, Callable[..., Any]]
    commit_candidate: Callable[..., str]


@dataclass(frozen=True, slots=True)
class ProviderDevelopmentalResult:
    provider_batch: ProviderBatch
    curriculum_digest: str
    staged_report: Any


def run_provider_developmental_training(
    *, provider_request: Mapping[str, Any],
    curriculum_builder: Callable[[ProviderBatch], DevelopmentalRunInputs],
    orchestrator: Any, max_stages: int = 6, resume: bool = False,
) -> ProviderDevelopmentalResult:
    """Stream, adapt, gate, build a curriculum, then execute registered D0-D5.

    The builder must turn the accepted typed rows into actual learner-specific
    episodes and a pinned group-disjoint split. It must not label unsupported
    domains as learned. The resulting manifest is bound to the exact accepted
    intake digest, and the G67 coordinator enforces six sequential stage gates.
    """
    if not isinstance(provider_request, Mapping):
        raise GaifiaError("provider_request must be a mapping")
    if not callable(curriculum_builder):
        raise GaifiaError("a real learner-backed curriculum builder is required")
    batch = prepare_provider_batch(**dict(provider_request))
    if not batch.normalized_rows:
        raise GaifiaError("provider batch has no accepted typed learning records")
    inputs = curriculum_builder(batch)
    if not isinstance(inputs, DevelopmentalRunInputs):
        raise GaifiaError("curriculum builder returned an invalid run contract")
    manifest = inputs.manifest
    if getattr(manifest, "curriculum_digest", None) != batch.intake_sha256:
        raise GaifiaError("staged manifest must bind the exact provider intake digest")
    if set(inputs.stage_runners) != set(STAGE_ORDER):
        missing = sorted(stage.value for stage in set(STAGE_ORDER) - set(inputs.stage_runners))
        raise GaifiaError(f"cannot launch incomplete D0-D5 learner stack; missing={missing}")
    if not callable(inputs.commit_candidate):
        raise GaifiaError("candidate promotion must use a transactional commit callback")
    report = run_developmental_curriculum(
        stage_runners=inputs.stage_runners, orchestrator=orchestrator,
        manifest=manifest, commit_candidate=inputs.commit_candidate,
        max_stages=max_stages, resume=resume,
    )
    return ProviderDevelopmentalResult(batch, stable_digest({
        "intake": batch.intake_sha256,
        "manifest": manifest.digest,
        "accepted": batch.rows_accepted,
        "revision": batch.revision,
    }), report)


__all__ = [
    "DevelopmentalRunInputs", "ProviderDevelopmentalResult",
    "run_provider_developmental_training",
]
