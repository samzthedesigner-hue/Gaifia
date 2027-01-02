"""G56: pinned dataset governance and three-way leakage-resistant splits.

Builds on G25's metadata eligibility and content fingerprint checks. This module
creates an immutable, digest-addressed split manifest; it does not train.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from typing import Iterable

from .core import GaifiaError, stable_digest
from .g25_curriculum import (
    DatasetMetadata, Experience, IntakeStatus, assess_dataset, fingerprint_text,
)


@dataclass(frozen=True, slots=True)
class DatasetSourcePin:
    dataset_id: str
    domain: str
    source_url: str
    creator: str
    version: str
    license_id: str
    license_url: str
    provenance_note: str
    content_fingerprint: str

    @classmethod
    def from_metadata(cls, metadata: DatasetMetadata) -> "DatasetSourcePin":
        decision = assess_dataset(metadata)
        if decision.status is not IntakeStatus.ELIGIBLE:
            raise GaifiaError("dataset is not eligible: " + "; ".join(decision.reasons))
        return cls(
            metadata.dataset_id, metadata.domain, metadata.source_url, metadata.creator,
            metadata.version, metadata.license_id, metadata.license_url,
            metadata.provenance_note, metadata.content_fingerprint,
        )


@dataclass(frozen=True, slots=True)
class SplitManifest:
    schema: int
    dataset_pin: DatasetSourcePin
    seed: int
    train_fraction: float
    validation_fraction: float
    test_fraction: float
    training_ids: tuple[str, ...]
    validation_ids: tuple[str, ...]
    test_ids: tuple[str, ...]
    group_assignments: tuple[tuple[str, str], ...]
    experience_groups: tuple[tuple[str, str], ...]
    rejected: tuple[str, ...]
    digest: str

    def __post_init__(self) -> None:
        if self.schema != 1:
            raise GaifiaError("unsupported split manifest schema")
        if self.seed < 0:
            raise GaifiaError("split seed cannot be negative")
        all_ids = self.training_ids + self.validation_ids + self.test_ids
        if len(set(all_ids)) != len(all_ids):
            raise GaifiaError("an experience appears in more than one split")
        assigned = dict(self.group_assignments)
        if len(assigned) != len(self.group_assignments):
            raise GaifiaError("duplicate group assignment")
        for ids, expected in (
            (self.training_ids, "train"),
            (self.validation_ids, "validation"),
            (self.test_ids, "test"),
        ):
            if not ids:
                raise GaifiaError(f"{expected} split must not be empty")
        group_to_split: dict[str, str] = {}
        for group, split in self.group_assignments:
            if split not in {"train", "validation", "test"}:
                raise GaifiaError("invalid split label")
            previous = group_to_split.setdefault(group, split)
            if previous != split:
                raise GaifiaError("group leakage across splits")
        id_to_group = dict(self.experience_groups)
        if len(id_to_group) != len(self.experience_groups) or set(id_to_group) != set(all_ids):
            raise GaifiaError("experience-to-group mapping must cover every assigned ID exactly once")
        for experience_id, group_id in self.experience_groups:
            if group_id not in assigned:
                raise GaifiaError("experience references an unassigned source group")
            expected_split = ("train" if experience_id in self.training_ids else
                              "validation" if experience_id in self.validation_ids else "test")
            if assigned[group_id] != expected_split:
                raise GaifiaError("experience group does not match its assigned split")
        if not _valid_digest(self.digest):
            raise GaifiaError("split manifest digest must be lowercase SHA-256")

    def payload(self) -> dict:
        return {
            "schema": self.schema,
            "dataset_pin": self.dataset_pin,
            "seed": self.seed,
            "fractions": [self.train_fraction, self.validation_fraction, self.test_fraction],
            "training_ids": self.training_ids,
            "validation_ids": self.validation_ids,
            "test_ids": self.test_ids,
            "group_assignments": self.group_assignments,
            "experience_groups": self.experience_groups,
            "rejected": self.rejected,
        }

    def verify(self) -> bool:
        return stable_digest(self.payload()) == self.digest


def _valid_digest(value: str) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(ch in "0123456789abcdef" for ch in value))


def build_split_manifest(
    metadata: DatasetMetadata,
    experiences: Iterable[Experience],
    *,
    seed: int = 0,
    train_fraction: float = 0.80,
    validation_fraction: float = 0.10,
    test_fraction: float = 0.10,
    max_records: int = 100_000,
) -> SplitManifest:
    """Pin source/licence/version and allocate whole source groups to 3 splits.

    At least three independent groups are required. Assignment is deterministic
    for a fixed seed and group set. Content duplicates are rejected globally,
    including duplicates assigned to different source groups.
    """
    pin = DatasetSourcePin.from_metadata(metadata)
    fractions = (train_fraction, validation_fraction, test_fraction)
    if any(not isinstance(x, (int, float)) or isinstance(x, bool)
           or not math.isfinite(x) or x <= 0 for x in fractions):
        raise GaifiaError("split fractions must be finite and positive")
    if not math.isclose(sum(fractions), 1.0, rel_tol=0.0, abs_tol=1e-9):
        raise GaifiaError("split fractions must sum to 1")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise GaifiaError("split seed must be a non-negative integer")
    if isinstance(max_records, bool) or not isinstance(max_records, int) or max_records < 3:
        raise GaifiaError("max_records must be an integer of at least 3")

    rejected: list[str] = []
    accepted: list[Experience] = []
    seen_ids: set[str] = set()
    seen_content: set[str] = set()
    for item in experiences:
        if len(accepted) >= max_records:
            rejected.append(f"{item.experience_id}:record_budget_exhausted")
            continue
        if (item.dataset_id != metadata.dataset_id or item.domain != metadata.domain
                or not item.experience_id.strip() or not item.group_id.strip()
                or not item.content.strip()):
            rejected.append(f"{item.experience_id}:source_or_required_field_mismatch")
            continue
        digest = fingerprint_text(item.content)
        if item.content_fingerprint != digest:
            rejected.append(f"{item.experience_id}:fingerprint_mismatch")
            continue
        if item.experience_id in seen_ids or digest in seen_content:
            rejected.append(f"{item.experience_id}:duplicate_id_or_content")
            continue
        seen_ids.add(item.experience_id)
        seen_content.add(digest)
        accepted.append(item)

    groups: dict[str, list[Experience]] = {}
    for item in accepted:
        groups.setdefault(item.group_id, []).append(item)
    if len(groups) < 3:
        raise GaifiaError("three-way split requires at least three independent groups")

    ranked = sorted(
        groups,
        key=lambda group: hashlib.sha256(
            f"{seed}:{metadata.content_fingerprint}:{group}".encode("utf-8")
        ).hexdigest(),
    )
    # Reserve at least one group per split, then greedily minimize target-size
    # deviation using only group sizes, never labels or task outcomes.
    targets = [train_fraction, validation_fraction, test_fraction]
    counts = [0, 0, 0]
    total = len(accepted)
    assignments: dict[str, str] = {}
    labels = ("train", "validation", "test")
    for index, group in enumerate(ranked):
        remaining = len(ranked) - index
        empty = [i for i, count in enumerate(counts) if count == 0]
        if remaining <= len(empty):
            chosen = empty[0]
        else:
            size = len(groups[group])
            chosen = min(
                range(3),
                key=lambda i: (counts[i] + size - targets[i] * total) ** 2
                - (counts[i] - targets[i] * total) ** 2,
            )
        assignments[group] = labels[chosen]
        counts[chosen] += len(groups[group])

    buckets = {"train": [], "validation": [], "test": []}
    for item in accepted:
        buckets[assignments[item.group_id]].append(item.experience_id)
    payload = {
        "schema": 1, "dataset_pin": pin, "seed": seed,
        "fractions": list(fractions),
        "training_ids": tuple(sorted(buckets["train"])),
        "validation_ids": tuple(sorted(buckets["validation"])),
        "test_ids": tuple(sorted(buckets["test"])),
        "group_assignments": tuple(sorted(assignments.items())),
        "experience_groups": tuple(sorted((item.experience_id, item.group_id) for item in accepted)),
        "rejected": tuple(rejected),
    }
    manifest = SplitManifest(
        1, pin, seed, *fractions,
        payload["training_ids"], payload["validation_ids"],
        payload["test_ids"], payload["group_assignments"],
        payload["experience_groups"], payload["rejected"], stable_digest(payload),
    )
    if not manifest.verify():
        raise GaifiaError("internal split manifest digest verification failed")
    return manifest


__all__ = ["DatasetSourcePin", "SplitManifest", "build_split_manifest"]
