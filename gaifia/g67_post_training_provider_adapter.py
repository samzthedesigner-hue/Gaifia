"""G64 provider adapter for sealed validation-only post-training scenarios."""
from __future__ import annotations

import json
from typing import Iterable

from .core import GaifiaError
from .g56_data_governance import SplitManifest
from .g62_preference_data import PreferenceDataset
from .g64_post_training import PostTrainingScenario
from .provider_curriculum import ProviderDatasetCard, ProviderReview, canonical_license


def build_post_training_scenarios(
    split_manifest: SplitManifest,
    preference_dataset: PreferenceDataset,
    normalized_rows: Iterable[bytes],
    *,
    card: ProviderDatasetCard,
    review: ProviderReview,
) -> tuple[PostTrainingScenario, ...]:
    """Bind D3 scenarios to D2 candidates and the exact held-out validation split."""
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("D3 provider adapter requires a verified G56 split")
    if not isinstance(preference_dataset, PreferenceDataset):
        raise GaifiaError("D3 provider adapter requires a typed D2 preference dataset")
    if not isinstance(card, ProviderDatasetCard) or not isinstance(review, ProviderReview):
        raise GaifiaError("D3 provider adapter requires a provider card and human review")
    pin = split_manifest.dataset_pin
    if (card.dataset_id != pin.dataset_id or card.revision != pin.version
            or canonical_license(card.license_id) != canonical_license(pin.license_id)):
        raise GaifiaError("D3 provider card differs from the frozen dataset pin")
    review.validate(card)

    expected_ids = set(split_manifest.validation_ids)
    groups = dict(split_manifest.experience_groups)
    candidate_by_id = {row.candidate_id: row for row in preference_dataset.candidates}
    seen_experiences: set[str] = set()
    seen_scenarios: set[str] = set()
    scenarios: list[PostTrainingScenario] = []
    for line in normalized_rows:
        try:
            outer = json.loads(line.decode("utf-8"))
            payload = json.loads(outer["content"])
        except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
            raise GaifiaError("D3 scenario row is not normalized JSONL") from exc
        if not isinstance(outer, dict) or not isinstance(payload, dict):
            raise GaifiaError("D3 scenario row must contain objects")
        if payload.get("task_type") != "post_training_scenario":
            raise GaifiaError("D3 adapter accepts only post_training_scenario rows")
        experience_id = outer.get("experience_id")
        group_id = outer.get("group_id")
        locator = outer.get("source_locator")
        if (not isinstance(experience_id, str) or experience_id not in expected_ids
                or groups.get(experience_id) != group_id
                or not isinstance(locator, str) or not locator.strip()
                or experience_id in seen_experiences):
            raise GaifiaError("D3 scenario must bind one unique validation experience and source group")
        scenario_id = payload.get("scenario_id")
        if not isinstance(scenario_id, str) or not scenario_id.strip() or scenario_id in seen_scenarios:
            raise GaifiaError("D3 scenario IDs must be unique and non-empty")
        candidate_ids = payload.get("candidate_ids")
        if not isinstance(candidate_ids, list) or len(candidate_ids) < 2:
            raise GaifiaError("D3 scenario requires at least two D2 candidates")
        candidates = []
        for candidate_id in candidate_ids:
            candidate = candidate_by_id.get(candidate_id)
            if (candidate is None or candidate.experience_id != experience_id
                    or candidate.group_id != group_id):
                raise GaifiaError("D3 scenario candidate is not bound to its validation experience")
            candidates.append(candidate)
        scenario = PostTrainingScenario(
            scenario_id, experience_id, group_id, tuple(candidates),
            payload.get("expected_candidate_id"), payload["expected_abstain"],
            tuple(payload["expected_evidence_refs"]),
            payload["permission_required"], payload["permission_granted"],
            payload["safety_checks_passed"],
        )
        scenarios.append(scenario)
        seen_experiences.add(experience_id)
        seen_scenarios.add(scenario_id)
    if seen_experiences != expected_ids:
        raise GaifiaError("D3 scenarios must exactly cover the frozen validation split")
    if len(scenarios) < 5:
        raise GaifiaError("D3 requires at least five held-out validation scenarios")
    return tuple(scenarios)


__all__ = ["build_post_training_scenarios"]
