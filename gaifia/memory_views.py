"""Logical memory views over one authoritative provenance-aware store.

Views are indexes, not separate databases. Retraction is non-destructive and
atomically invalidates dependent records; contradictions are surfaced rather
than silently resolved.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .core import CognitiveRecord, GaifiaError, RecordStatus, stable_digest
from .persistent_store import PersistentCognitiveStore


_VIEW_KINDS = {
    "working": frozenset({"working_memory"}),
    "episodic": frozenset({"cognitive_episode"}),
    "semantic": frozenset({
        "semantic_fact", "semantic_concept", "knowledge_fact",
        "relational_fact", "fact", "native_memory", "identity_self_model",
    }),
    "procedural": frozenset({
        "procedure", "procedure_proposal", "consolidation_candidate",
    }),
    "meta_procedural": frozenset({
        "meta_procedure", "meta_policy", "meta_rule",
        "learning_preference", "meta_judgement", "preference_ranker",
    }),
    "lexical": frozenset({
        "lexical_entry", "language_construction", "lexical_construction",
        "language_observation",
    }),
    "evidence_history": frozenset({
        "foundation_source_manifest", "learning_experience", "evidence_record",
        "evaluation_report", "transfer_evidence", "inquiry_evidence",
        "hypothesis_evidence", "validation_evidence", "experiment_evidence",
        "qualification_evidence",
    }),
    "evidence_history": frozenset({
        "foundation_source_manifest", "learning_experience", "evidence_record",
        "evaluation_report", "transfer_evidence", "inquiry_evidence",
        "hypothesis_evidence", "validation_evidence", "experiment_evidence",
    }),
}


@dataclass(frozen=True, slots=True)
class Contradiction:
    claim_key: str
    record_ids: tuple[str, ...]
    polarities: tuple[bool, ...]


@dataclass(frozen=True, slots=True)
class RecomputeCandidate:
    record_id: str
    kind: str
    replacement_dependencies: tuple[str, ...]
    next_version: int


@dataclass(frozen=True, slots=True)
class RevisionResult:
    prior_record_id: str
    replacement_record_id: str
    invalidated_record_ids: tuple[str, ...]
    replacement_version: int


@dataclass(frozen=True, slots=True)
class InvalidationResult:
    retracted_record_id: str
    invalidated_record_ids: tuple[str, ...]
    statuses: dict[str, str]


class SharedCognitiveMemory:
    """Seven logical views backed by exactly one PersistentCognitiveStore."""

    VERSION = "1"

    def __init__(self, store: PersistentCognitiveStore, *, max_scan: int = 100_000):
        if max_scan < 1:
            raise GaifiaError("max_scan must be positive")
        self.store = store
        self.max_scan = max_scan

    @property
    def view_names(self) -> tuple[str, ...]:
        return tuple(_VIEW_KINDS)

    def view(self, name: str, *, status: RecordStatus | None = None) -> tuple[CognitiveRecord, ...]:
        if name not in _VIEW_KINDS:
            raise GaifiaError("unknown logical memory view")
        rows = self.store.records(status=status)
        if len(rows) > self.max_scan:
            raise GaifiaError("memory view scan exceeds configured record budget")
        return tuple(row for row in rows if row.kind in _VIEW_KINDS[name])

    def memberships(self, record_id: str) -> tuple[str, ...]:
        record = self.store.get(record_id)
        if record is None:
            raise GaifiaError("unknown cognitive record")
        return tuple(name for name, kinds in _VIEW_KINDS.items()
                     if record.kind in kinds)

    def dependent_records(self, record_id: str, *, recursive: bool = True) -> tuple[str, ...]:
        rows = self.store.records()
        if not any(row.record_id == record_id for row in rows):
            raise GaifiaError("unknown cognitive record")
        if len(rows) > self.max_scan:
            raise GaifiaError("dependency scan exceeds configured record budget")
        found: set[str] = set()
        frontier = {record_id}
        while frontier:
            next_frontier = {
                row.record_id for row in rows
                if row.record_id not in found and row.record_id not in frontier
                and any(dep in frontier for dep in row.dependencies)
            }
            if not next_frontier:
                break
            found.update(next_frontier)
            if not recursive:
                break
            frontier = next_frontier
        return tuple(sorted(found))

    def retract(self, record_id: str) -> InvalidationResult:
        """Retract one source and dispute all active transitive dependents atomically."""
        expected_store_digest = stable_digest(self.store.snapshot())
        source = self.store.get(record_id)
        if source is None:
            raise GaifiaError("unknown cognitive record")
        if source.kind == "identity_self_model":
            raise GaifiaError("founder-authored identity seed is protected from ordinary forgetting")
        dependents = self.dependent_records(record_id, recursive=True)
        changes = {record_id: RecordStatus.RETRACTED}
        for dependent_id in dependents:
            row = self.store.get(dependent_id)
            if row is not None and row.status is RecordStatus.ACTIVE:
                changes[dependent_id] = RecordStatus.DISPUTED
        expected_versions = {record_id: source.version}
        for dependent_id in dependents:
            dependent = self.store.get(dependent_id)
            if dependent is not None and dependent.status is RecordStatus.ACTIVE:
                expected_versions[dependent_id] = dependent.version
        updated = self.store.replace_status_many(
            changes, expected_versions=expected_versions,
            expected_store_digest=expected_store_digest,
        )
        return InvalidationResult(
            record_id, tuple(sorted(key for key in changes if key != record_id)),
            {key: row.status.value for key, row in sorted(updated.items())},
        )

    def revise(self, record_id: str, replacement: CognitiveRecord) -> RevisionResult:
        """Atomically supersede a record and dispute its active dependents.

        The replacement is a new independently-provenanced record. It does not
        depend on the retracted record; the supersedes link is audit metadata,
        not a logical dependency.
        """
        expected_store_digest = stable_digest(self.store.snapshot())
        prior = self.store.get(record_id)
        if prior is None:
            raise GaifiaError("unknown cognitive record")
        if prior.kind == "identity_self_model":
            raise GaifiaError("founder-authored identity seed requires an explicit approved seed migration")
        if not isinstance(replacement, CognitiveRecord):
            raise GaifiaError("replacement must be a CognitiveRecord")
        if replacement.record_id == record_id or self.store.get(replacement.record_id) is not None:
            raise GaifiaError("replacement record ID must be new")
        if replacement.kind != prior.kind:
            raise GaifiaError("replacement must preserve the logical record kind")
        if replacement.version not in (1, prior.version + 1):
            raise GaifiaError("stale cognitive-memory replacement version")
        if record_id in replacement.dependencies:
            raise GaifiaError("replacement cannot depend on the record it supersedes")
        if replacement.status is not RecordStatus.ACTIVE:
            raise GaifiaError("replacement record must be active")
        for dependency in replacement.dependencies:
            dependency_record = self.store.get(dependency)
            if dependency_record is None:
                raise GaifiaError("replacement dependency is unknown: " + dependency)
            if dependency_record.status is not RecordStatus.ACTIVE:
                raise GaifiaError("replacement dependencies must all be active")
        dependents = self.dependent_records(record_id, recursive=True)
        changes = {record_id: RecordStatus.RETRACTED}
        for dependent_id in dependents:
            dependent = self.store.get(dependent_id)
            if dependent is not None and dependent.status is RecordStatus.ACTIVE:
                changes[dependent_id] = RecordStatus.DISPUTED
        payload = dict(replacement.payload)
        if "supersedes_record_id" in payload:
            raise GaifiaError("replacement payload cannot predefine supersedes_record_id")
        payload["supersedes_record_id"] = record_id
        revised = CognitiveRecord(
            record_id=replacement.record_id,
            kind=replacement.kind,
            payload=payload,
            provenance=replacement.provenance,
            dependencies=replacement.dependencies,
            status=RecordStatus.ACTIVE,
            version=prior.version + 1,
        )
        expected_versions = {record_id: prior.version}
        for dependent_id in dependents:
            dependent = self.store.get(dependent_id)
            if dependent is not None and dependent.status is RecordStatus.ACTIVE:
                expected_versions[dependent_id] = dependent.version
        self.store.add_and_replace_status(
            revised, changes, expected_versions=expected_versions,
            expected_store_digest=expected_store_digest,
        )
        return RevisionResult(record_id, revised.record_id,
                              tuple(sorted(key for key in changes if key != record_id)),
                              revised.version)

    def recomputation_queue(self) -> tuple[RecomputeCandidate, ...]:
        """Return disputed records whose dependencies are now all usable.

        Retracted dependencies are remapped only through one active replacement
        carrying the corresponding supersedes_record_id. Dependents of disputed
        records remain blocked until their prerequisites are recomputed.
        """
        rows = self.store.records()
        if len(rows) > self.max_scan:
            raise GaifiaError("recomputation scan exceeds configured record budget")
        by_id = {row.record_id: row for row in rows}
        replacements: dict[str, list[str]] = {}
        for row in rows:
            supersedes = row.payload.get("supersedes_record_id")
            if row.status is RecordStatus.ACTIVE and isinstance(supersedes, str):
                replacements.setdefault(supersedes, []).append(row.record_id)
        candidates = []
        for row in rows:
            if row.status is not RecordStatus.DISPUTED:
                continue
            remapped = []
            ready = True
            for dependency in row.dependencies:
                source = by_id.get(dependency)
                if source is None:
                    ready = False
                    break
                if source.status is RecordStatus.ACTIVE:
                    remapped.append(dependency)
                elif source.status is RecordStatus.RETRACTED:
                    active_replacements = replacements.get(dependency, ())
                    if len(active_replacements) != 1:
                        ready = False
                        break
                    remapped.append(active_replacements[0])
                else:
                    ready = False
                    break
            if ready:
                candidates.append(RecomputeCandidate(
                    row.record_id, row.kind, tuple(sorted(remapped)), row.version + 1,
                ))
        return tuple(sorted(candidates, key=lambda item: (len(item.replacement_dependencies),
                                                            item.record_id)))

    def recompute(self, record_id: str, replacement: CognitiveRecord) -> RevisionResult:
        """Commit a caller-recomputed record only when its dependencies are ready."""
        candidate = next((item for item in self.recomputation_queue()
                          if item.record_id == record_id), None)
        if candidate is None:
            raise GaifiaError("record is blocked from recomputation until dependencies are repaired")
        if tuple(sorted(replacement.dependencies)) != candidate.replacement_dependencies:
            raise GaifiaError("recomputed record dependencies do not match the repair plan")
        if replacement.version not in (1, candidate.next_version):
            raise GaifiaError("recomputed record version is incompatible")
        return self.revise(record_id, replacement)

    def contradictions(self, *, record_id: str | None = None) -> tuple[Contradiction, ...]:
        """Find explicit opposite-polarity claims sharing a caller-defined key."""
        all_rows = self.store.records()
        if record_id is not None and not any(row.record_id == record_id for row in all_rows):
            raise GaifiaError("unknown cognitive record")
        rows = tuple(row for row in all_rows if row.status is RecordStatus.ACTIVE)
        if len(rows) > self.max_scan:
            raise GaifiaError("contradiction scan exceeds configured record budget")
        grouped: dict[str, list[tuple[str, bool]]] = {}
        for row in rows:
            key, polarity = row.payload.get("claim_key"), row.payload.get("polarity")
            if (isinstance(key, str) and key.strip()
                    and isinstance(polarity, bool)):
                grouped.setdefault(key, []).append((row.record_id, polarity))
        found = []
        for key, claims in sorted(grouped.items()):
            if record_id is not None and not any(rid == record_id for rid, _ in claims):
                continue
            polarities = {polarity for _, polarity in claims}
            if polarities == {False, True}:
                found.append(Contradiction(
                    key, tuple(sorted(rid for rid, _ in claims)),
                    tuple(sorted(polarity for _, polarity in claims)),
                ))
        return tuple(found)

    def mark_contradictions_disputed(self, *, record_id: str | None = None) -> tuple[str, ...]:
        expected_store_digest = stable_digest(self.store.snapshot())
        conflicts = self.contradictions(record_id=record_id)
        ids = sorted({rid for conflict in conflicts for rid in conflict.record_ids})
        if not ids:
            return ()
        expected_versions = {
            rid: self.store.get(rid).version for rid in ids
        }
        self.store.replace_status_many(
            {rid: RecordStatus.DISPUTED for rid in ids},
            expected_versions=expected_versions,
            expected_store_digest=expected_store_digest,
        )
        return tuple(ids)

    def consistency_report(self) -> dict:
        """Audit view membership and dependency status over one store snapshot."""
        rows = self.store.records()
        if len(rows) > self.max_scan:
            raise GaifiaError("memory consistency scan exceeds configured record budget")
        by_id = {row.record_id: row for row in rows}
        memberships: dict[str, list[str]] = {}
        for row in rows:
            memberships[row.record_id] = [
                name for name, kinds in _VIEW_KINDS.items() if row.kind in kinds
            ]
        dangling = sorted(
            f"{row.record_id}->{dependency}"
            for row in rows for dependency in row.dependencies if dependency not in by_id
        )
        inactive_dependencies = sorted(
            f"{row.record_id}->{dependency}:{by_id[dependency].status.value}"
            for row in rows if row.status is RecordStatus.ACTIVE
            for dependency in row.dependencies
            if dependency in by_id and by_id[dependency].status is not RecordStatus.ACTIVE
        )
        multiply_indexed = sorted(
            record_id for record_id, names in memberships.items() if len(names) > 1
        )
        unclassified = sorted(
            record_id for record_id, names in memberships.items() if not names
        )
        grouped: dict[str, set[bool]] = {}
        for row in rows:
            key, polarity = row.payload.get("claim_key"), row.payload.get("polarity")
            if (row.status is RecordStatus.ACTIVE and isinstance(key, str)
                    and key.strip() and isinstance(polarity, bool)):
                grouped.setdefault(key, set()).add(polarity)
        conflict_count = sum(polarities == {False, True} for polarities in grouped.values())
        valid = not dangling and not inactive_dependencies and not multiply_indexed
        return {
            "schema": 2,
            "single_authoritative_store": True,
            "record_count": len(rows),
            "dependency_edge_count": sum(len(row.dependencies) for row in rows),
            "view_counts": {name: sum(name in memberships[row.record_id] for row in rows)
                            for name in self.view_names},
            "unclassified_record_ids": unclassified,
            "multiply_indexed_record_ids": multiply_indexed,
            "dangling_dependencies": dangling,
            "active_records_with_inactive_dependencies": inactive_dependencies,
            "unresolved_active_contradictions": conflict_count,
            "integrity": "valid" if valid else "invalid",
        }


__all__ = [
    "Contradiction", "InvalidationResult", "RecomputeCandidate", "RevisionResult", "SharedCognitiveMemory",
]
