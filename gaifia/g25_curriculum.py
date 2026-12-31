"""G25: metadata-first curriculum intake and leakage-safe experience partitioning.

Discovery records are not training data. This module deliberately performs no
network access and never interprets imported text as learned competence.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
import re
from typing import Iterable


class IntakeStatus(str, Enum):
    ELIGIBLE = "eligible"
    REJECTED = "rejected"
    QUARANTINED = "quarantined"


DOMAINS = (
    "programming", "software_engineering", "computer_science", "engineering",
    "mathematics", "formal_sciences", "physics", "chemistry", "biology",
    "earth_sciences", "natural_sciences", "languages", "linguistics",
    "humanities", "history", "geography", "social_sciences", "economics",
    "health_knowledge", "medicine", "psychology", "education",
    "practical_skills", "creative_skills", "creative_arts", "arts_literature",
)

# Conservative allowlist for automated intake. Other licences require human
# review; this is a policy gate, not a legal determination.
AUTOMATED_LICENSES = frozenset({
    "CC0-1.0", "CC-BY-4.0", "CC-BY-3.0", "CC-BY-SA-4.0",
    "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause",
    "ISC", "0BSD", "Unlicense",
})
URL_RE = re.compile(r"^https://[^\s]+$")


@dataclass(frozen=True, slots=True)
class DatasetMetadata:
    dataset_id: str
    title: str
    domain: str
    source_url: str
    creator: str
    license_id: str
    license_url: str
    version: str
    provenance_note: str
    quality_score: float
    record_count: int
    content_fingerprint: str
    safety_reviewed: bool = False
    contains_personal_data: bool = False
    known_benchmark_contamination: bool = False
    executable_payloads: bool = False


@dataclass(frozen=True, slots=True)
class IntakeDecision:
    dataset_id: str
    status: IntakeStatus
    reasons: tuple[str, ...]
    fingerprint: str


@dataclass(frozen=True, slots=True)
class Experience:
    experience_id: str
    dataset_id: str
    domain: str
    group_id: str
    content: str
    content_fingerprint: str
    source_locator: str | None = None


@dataclass(frozen=True, slots=True)
class ExperienceSplit:
    training: tuple[Experience, ...]
    validation: tuple[Experience, ...]
    rejected: tuple[str, ...]


def fingerprint_text(value: str) -> str:
    return hashlib.sha256(" ".join(value.casefold().split()).encode("utf-8")).hexdigest()


def assess_dataset(metadata: DatasetMetadata) -> IntakeDecision:
    reasons: list[str] = []
    if not metadata.dataset_id.strip() or not metadata.title.strip():
        reasons.append("missing dataset identity or title")
    if metadata.domain not in DOMAINS:
        reasons.append("unknown domain")
    if not URL_RE.match(metadata.source_url):
        reasons.append("source URL must be HTTPS")
    if not metadata.creator.strip() or not metadata.version.strip():
        reasons.append("creator and version are required for provenance")
    if metadata.license_id not in AUTOMATED_LICENSES:
        reasons.append("licence is missing or outside the automated allowlist")
    if not URL_RE.match(metadata.license_url):
        reasons.append("explicit HTTPS licence URL is required")
    if not metadata.provenance_note.strip():
        reasons.append("provenance note is required")
    if not 0.0 <= metadata.quality_score <= 1.0:
        reasons.append("quality score must be within [0, 1]")
    elif metadata.quality_score < 0.70:
        reasons.append("quality score below 0.70 threshold")
    if metadata.record_count <= 0:
        reasons.append("record count must be positive")
    if not re.fullmatch(r"[0-9a-f]{64}", metadata.content_fingerprint):
        reasons.append("content fingerprint must be a SHA-256 hex digest")
    if metadata.known_benchmark_contamination:
        reasons.append("known benchmark contamination")
    if metadata.contains_personal_data:
        reasons.append("personal data requires separate privacy review")
    if metadata.executable_payloads:
        reasons.append("executable payloads are not accepted by curriculum intake")
    if reasons:
        return IntakeDecision(metadata.dataset_id, IntakeStatus.REJECTED,
                              tuple(reasons), metadata.content_fingerprint)
    if not metadata.safety_reviewed:
        return IntakeDecision(metadata.dataset_id, IntakeStatus.QUARANTINED,
                              ("safety review is incomplete",),
                              metadata.content_fingerprint)
    return IntakeDecision(metadata.dataset_id, IntakeStatus.ELIGIBLE, (),
                          metadata.content_fingerprint)


def assess_catalog(items: Iterable[DatasetMetadata]) -> tuple[IntakeDecision, ...]:
    """Fail closed on duplicate corpus fingerprints, independent of dataset ID."""
    records = tuple(items)
    counts: dict[str, int] = {}
    for item in records:
        counts[item.content_fingerprint] = counts.get(item.content_fingerprint, 0) + 1
    decisions = []
    for item in records:
        decision = assess_dataset(item)
        if counts[item.content_fingerprint] > 1 and decision.status == IntakeStatus.ELIGIBLE:
            decision = IntakeDecision(
                item.dataset_id, IntakeStatus.REJECTED,
                ("duplicate dataset fingerprint in catalog",),
                item.content_fingerprint,
            )
        decisions.append(decision)
    return tuple(decisions)


def split_experiences(
    experiences: Iterable[Experience], *, validation_fraction: float = 0.25,
    max_records: int = 10_000,
) -> ExperienceSplit:
    """Deterministic group-disjoint split; duplicate content is quarantined.

    Group IDs (e.g. repository family, author/work family, source document,
    problem family) never cross the split. Validation is selected by stable
    hash ordering, not by inspecting labels or outcomes.
    """
    if not 0.0 < validation_fraction < 1.0:
        raise ValueError("validation_fraction must be between 0 and 1")
    if max_records < 2:
        raise ValueError("max_records must be at least 2")
    accepted: list[Experience] = []
    rejected: list[str] = []
    seen_ids: set[str] = set()
    seen_content: set[str] = set()
    for item in experiences:
        if len(accepted) >= max_records:
            rejected.append(item.experience_id + ":record_budget_exhausted")
            continue
        if not item.experience_id or not item.group_id or not item.content.strip():
            rejected.append(item.experience_id + ":missing_required_field")
            continue
        digest = fingerprint_text(item.content)
        if item.content_fingerprint != digest:
            rejected.append(item.experience_id + ":fingerprint_mismatch")
            continue
        if item.experience_id in seen_ids or digest in seen_content:
            rejected.append(item.experience_id + ":duplicate_experience")
            continue
        seen_ids.add(item.experience_id)
        seen_content.add(digest)
        accepted.append(item)
    groups: dict[str, list[Experience]] = {}
    for item in accepted:
        groups.setdefault(item.group_id, []).append(item)
    if len(groups) < 2:
        return ExperienceSplit((), (), tuple(rejected + [
            "split_requires_at_least_two_independent_groups"
        ]))
    ranked = sorted(groups, key=lambda key: hashlib.sha256(key.encode()).hexdigest())
    validation_count = max(1, min(len(ranked) - 1,
                                  round(len(ranked) * validation_fraction)))
    validation_groups = set(ranked[:validation_count])
    training = tuple(x for x in accepted if x.group_id not in validation_groups)
    validation = tuple(x for x in accepted if x.group_id in validation_groups)
    return ExperienceSplit(training, validation, tuple(rejected))


__all__ = [
    "AUTOMATED_LICENSES", "DOMAINS", "DatasetMetadata", "Experience",
    "ExperienceSplit", "IntakeDecision", "IntakeStatus", "assess_catalog",
    "assess_dataset", "fingerprint_text", "split_experiences",
]
