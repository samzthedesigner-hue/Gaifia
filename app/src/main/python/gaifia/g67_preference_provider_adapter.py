"""G62 human-preference provider adapter bound to a frozen G56 split."""
from __future__ import annotations

import json
from typing import Iterable

from .core import GaifiaError, Provenance
from .g56_data_governance import SplitManifest
from .g62_preference_data import (
    PairwisePreference, PreferenceCandidate, PreferenceDataset, PreferenceRubric,
)
from .provider_curriculum import ProviderDatasetCard, ProviderReview, canonical_license


def build_preference_dataset(
    split_manifest: SplitManifest,
    normalized_rows: Iterable[bytes],
    rubric: PreferenceRubric,
    *,
    card: ProviderDatasetCard,
    review: ProviderReview,
) -> PreferenceDataset:
    """Convert one blinded human/expert comparison per split experience into G62 data."""
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("preference adapter requires a verified G56 split")
    if not isinstance(rubric, PreferenceRubric):
        raise GaifiaError("preference adapter requires a typed G62 rubric")
    if not isinstance(card, ProviderDatasetCard) or not isinstance(review, ProviderReview):
        raise GaifiaError("preference adapter requires a provider card and human review")
    pin = split_manifest.dataset_pin
    if (card.dataset_id != pin.dataset_id or card.revision != pin.version
            or canonical_license(card.license_id) != canonical_license(pin.license_id)):
        raise GaifiaError("preference provider card differs from the frozen dataset pin")
    review.validate(card)

    groups = dict(split_manifest.experience_groups)
    expected_ids = set(split_manifest.training_ids + split_manifest.validation_ids
                       + split_manifest.test_ids)
    seen_experiences: set[str] = set()
    candidates: list[PreferenceCandidate] = []
    judgements: list[PairwisePreference] = []
    seen_candidate_ids: set[str] = set()
    seen_judgement_ids: set[str] = set()
    for line in normalized_rows:
        try:
            outer = json.loads(line.decode("utf-8"))
            payload = json.loads(outer["content"])
        except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
            raise GaifiaError("preference provider row is not normalized JSONL") from exc
        if not isinstance(outer, dict) or not isinstance(payload, dict):
            raise GaifiaError("preference provider row must contain objects")
        if payload.get("task_type") != "preference_judgement":
            raise GaifiaError("preference provider accepts only preference_judgement rows")
        experience_id, group_id, locator = (
            outer.get("experience_id"), outer.get("group_id"), outer.get("source_locator")
        )
        if (not isinstance(experience_id, str) or not experience_id.strip()
                or not isinstance(group_id, str) or not group_id.strip()
                or not isinstance(locator, str) or not locator.strip()):
            raise GaifiaError("preference row requires stable experience/group/source IDs")
        if (experience_id not in expected_ids or groups.get(experience_id) != group_id
                or experience_id in seen_experiences):
            raise GaifiaError("preference row is duplicate or outside its frozen source group")
        seen_experiences.add(experience_id)
        if payload.get("rubric_id") != rubric.rubric_id:
            raise GaifiaError("preference row uses a different rubric identity")
        candidate_rows = payload.get("candidates")
        if not isinstance(candidate_rows, list) or len(candidate_rows) != 2:
            raise GaifiaError("preference row must contain exactly two blinded candidates")
        provenance = Provenance(
            pin.dataset_id, "preference_candidate", revision=pin.version, locator=locator,
        )
        local_ids = []
        for row in candidate_rows:
            candidate_id = row.get("candidate_id") if isinstance(row, dict) else None
            if (not isinstance(candidate_id, str) or not candidate_id.strip()
                    or candidate_id in seen_candidate_ids):
                raise GaifiaError("preference candidate IDs must be unique and non-empty")
            seen_candidate_ids.add(candidate_id)
            local_ids.append(candidate_id)
            features = row.get("features")
            if not isinstance(features, dict) or set(features) != set(rubric.feature_names):
                raise GaifiaError("preference candidate feature schema differs from the rubric")
            candidates.append(PreferenceCandidate(
                candidate_id, experience_id, group_id, rubric.rubric_id, features,
                row["hard_constraints_passed"], tuple(row.get("safety_flags", ())),
                tuple(row.get("evidence_refs", ())), provenance,
            ))
        role = payload["annotator_role"]
        judgement_id = payload.get("judgement_id")
        if (not isinstance(judgement_id, str) or not judgement_id.strip()
                or judgement_id in seen_judgement_ids):
            raise GaifiaError("preference judgement IDs must be unique and non-empty")
        seen_judgement_ids.add(judgement_id)
        left, right = payload["left_candidate_id"], payload["right_candidate_id"]
        if {left, right} != set(local_ids):
            raise GaifiaError("preference judgement does not bind the two presented candidates")
        judgement_provenance = Provenance(
            pin.dataset_id,
            "human_preference" if role == "human" else "expert_preference",
            revision=pin.version, locator=locator,
        )
        judgements.append(PairwisePreference(
            judgement_id, experience_id, group_id, left, right,
            payload["preferred_candidate_id"], tuple(payload["display_order"]),
            rubric.rubric_id, payload["annotator_id"], role,
            payload["confidence"], payload["rationale"], judgement_provenance,
        ))
    if seen_experiences != expected_ids:
        raise GaifiaError("preference rows must exactly cover the frozen G56 split")
    return PreferenceDataset(rubric, split_manifest, tuple(candidates), tuple(judgements))


__all__ = ["build_preference_dataset"]
