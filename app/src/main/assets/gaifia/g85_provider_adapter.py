"""G85 adapters from governed provider rows into sealed D0 evidence.

Only explicit structured relational annotations are accepted. Provider text is
never parsed heuristically or promoted to evidence by this adapter.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Iterable, Mapping

from .core import Atom, GaifiaError, Term, TermKind, stable_digest
from .g56_data_governance import SplitManifest
from .g58_foundational_acquisition import FoundationalEvidence, FoundationalTask
from .g85_compositional_transfer import CompositionalTransferChallenge
from .g85_foundational_stage import HeldOutAcquisitionChallenge


@dataclass(frozen=True, slots=True)
class FoundationalProviderExample:
    experience_id: str
    group_id: str
    task_id: str
    procedure_id: str
    domain: str
    target_predicate: str
    family: str
    facts: tuple[Atom, ...]
    positive: tuple[Atom, ...]
    negative: tuple[Atom, ...]
    source_locator: str

    def __post_init__(self) -> None:
        for name in ("experience_id", "group_id", "task_id", "procedure_id",
                     "domain", "target_predicate", "source_locator"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(name + " must be non-empty")
        if self.family not in ("chain", "branching"):
            raise GaifiaError("foundational family must be chain or branching")
        for name in ("facts", "positive", "negative"):
            rows = tuple(getattr(self, name))
            if any(not isinstance(atom, Atom) for atom in rows):
                raise GaifiaError(name + " must contain typed atoms")
            object.__setattr__(self, name, rows)
        if not self.positive or not self.negative:
            raise GaifiaError("each provider example needs positive and negative labels")
        if any(atom.predicate == self.target_predicate for atom in self.facts):
            raise GaifiaError("target predicate leakage in provider facts")
        if any(atom.predicate != self.target_predicate
               for atom in self.positive + self.negative):
            raise GaifiaError("provider labels must use the task target predicate")
        if set(self.positive) & set(self.negative):
            raise GaifiaError("provider example has contradictory labels")


@dataclass(frozen=True, slots=True)
class FoundationalProviderParts:
    tasks: tuple[FoundationalTask, ...]
    test_evidence: dict[str, tuple[FoundationalEvidence, ...]]
    calibration_evidence: dict[str, tuple[FoundationalEvidence, ...]]


def _decode_normalized_row(normalized_line: bytes) -> tuple[dict, dict]:
    if not isinstance(normalized_line, bytes):
        raise GaifiaError("provider row must be normalized JSONL bytes")
    try:
        outer = json.loads(normalized_line.decode("utf-8"))
        if not isinstance(outer, dict):
            raise TypeError("outer row is not an object")
        payload = json.loads(outer["content"])
    except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        raise GaifiaError("provider row is not valid normalized JSONL") from exc
    if not isinstance(payload, dict):
        raise GaifiaError("provider content must decode to an object")
    return outer, payload


def _atom(value: object, *, default_type: str = "entity") -> Atom:
    if not isinstance(value, dict):
        raise GaifiaError("provider atom must be an object")
    predicate = value.get("predicate")
    arguments = value.get("arguments")
    context = value.get("context", "default")
    if (not isinstance(predicate, str) or not predicate.strip()
            or not isinstance(arguments, list) or not arguments
            or not isinstance(context, str) or not context.strip()):
        raise GaifiaError("provider atom has invalid predicate, arguments or context")
    terms = []
    for item in arguments:
        if isinstance(item, str) and item.strip():
            terms.append(Term(item.strip(), TermKind.CONSTANT, default_type))
        elif (isinstance(item, Mapping)
              and isinstance(item.get("name"), str) and item["name"].strip()
              and isinstance(item.get("type_name", default_type), str)
              and item.get("type_name", default_type).strip()):
            terms.append(Term(item["name"].strip(), TermKind.CONSTANT,
                              item.get("type_name", default_type).strip()))
        else:
            raise GaifiaError("provider evidence arguments must be typed ground constants")
    return Atom(predicate.strip(), tuple(terms), context)


def _transfer_ground_atom(value: object) -> Atom:
    if not isinstance(value, Mapping):
        raise GaifiaError("transfer fact must be an object")
    predicate = value.get("predicate")
    arguments = value.get("arguments")
    context = value.get("context", "default")
    if (not isinstance(predicate, str) or not predicate.strip()
            or not isinstance(arguments, list) or not arguments
            or not isinstance(context, str) or not context.strip()):
        raise GaifiaError("transfer fact has invalid predicate, arguments or context")
    terms = []
    for argument in arguments:
        if (not isinstance(argument, Mapping)
                or not isinstance(argument.get("name"), str) or not argument["name"].strip()
                or not isinstance(argument.get("type_name"), str) or not argument["type_name"].strip()):
            raise GaifiaError("transfer fact terms require names and types")
        terms.append(Term(argument["name"].strip(), TermKind.CONSTANT,
                          argument["type_name"].strip()))
    return Atom(predicate.strip(), tuple(terms), context)


def parse_foundational_provider_row(normalized_line: bytes) -> FoundationalProviderExample:
    """Parse one G77-G80 normalized JSONL row without inventing annotations."""
    outer, payload = _decode_normalized_row(normalized_line)
    if payload.get("task_type") != "foundational_relational_example":
        raise GaifiaError("provider row is not a foundational relational example")
    domain = payload.get("domain")
    if not isinstance(domain, str) or not domain.strip():
        raise GaifiaError("foundational example domain is required")
    for key in ("task_id", "procedure_id", "target_predicate", "family"):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            raise GaifiaError("foundational example is missing " + key)
    facts, positive, negative = (
        payload.get("facts"), payload.get("positive"), payload.get("negative"),
    )
    if not all(isinstance(rows, list) for rows in (facts, positive, negative)):
        raise GaifiaError("foundational facts and labels must be arrays")
    for key in ("experience_id", "group_id", "source_locator"):
        if not isinstance(outer.get(key), str) or not outer[key].strip():
            raise GaifiaError("provider row requires string " + key)
    return FoundationalProviderExample(
        outer["experience_id"], outer["group_id"], payload["task_id"],
        payload["procedure_id"], domain, payload["target_predicate"],
        payload["family"], tuple(_atom(row) for row in facts),
        tuple(_atom(row) for row in positive), tuple(_atom(row) for row in negative),
        outer["source_locator"],
    )


def build_foundational_provider_parts(
    split_manifest: SplitManifest,
    normalized_rows: Iterable[bytes],
    *,
    calibration_group_count: int = 2,
) -> FoundationalProviderParts:
    """Build G58 tasks plus disjoint G59 test/calibration evidence from a G56 split."""
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("G85 provider adapter requires a verified G56 split manifest")
    if (isinstance(calibration_group_count, bool)
            or not isinstance(calibration_group_count, int)
            or calibration_group_count < 2):
        raise GaifiaError("calibration requires at least two independent groups")
    parsed = tuple(parse_foundational_provider_row(line) for line in normalized_rows)
    if not parsed:
        raise GaifiaError("foundational provider stream is empty")
    if len({row.experience_id for row in parsed}) != len(parsed):
        raise GaifiaError("foundational provider stream contains duplicate experience IDs")
    pin = split_manifest.dataset_pin
    id_to_group = dict(split_manifest.experience_groups)
    assigned_ids = set(split_manifest.training_ids + split_manifest.validation_ids
                       + split_manifest.test_ids)
    if {row.experience_id for row in parsed} != assigned_ids:
        raise GaifiaError("provider rows must exactly cover the frozen G56 split manifest")
    by_task: dict[str, list[FoundationalProviderExample]] = {}
    identity: dict[str, tuple[str, str, str, str]] = {}
    for row in parsed:
        if id_to_group.get(row.experience_id) != row.group_id:
            raise GaifiaError("provider example group differs from the G56 manifest")
        if row.domain != pin.domain:
            raise GaifiaError("task domain differs from the pinned provider domain")
        key = (row.procedure_id, row.target_predicate, row.family, row.domain)
        previous = identity.setdefault(row.task_id, key)
        if previous != key:
            raise GaifiaError("one foundational task has inconsistent procedure metadata")
        by_task.setdefault(row.task_id, []).append(row)

    tasks: list[FoundationalTask] = []
    test_evidence: dict[str, tuple[FoundationalEvidence, ...]] = {}
    calibration_evidence: dict[str, tuple[FoundationalEvidence, ...]] = {}
    train_ids = set(split_manifest.training_ids)
    validation_ids = set(split_manifest.validation_ids)
    test_ids = set(split_manifest.test_ids)
    for task_id in sorted(by_task):
        rows = by_task[task_id]
        procedure_id, target_predicate, family, domain = identity[task_id]

        def evidence(row: FoundationalProviderExample) -> FoundationalEvidence:
            return FoundationalEvidence(
                row.experience_id, row.group_id, row.facts, row.positive,
                row.negative, row.source_locator,
            )

        training = tuple(evidence(row) for row in rows if row.experience_id in train_ids)
        validation_rows = tuple(row for row in rows if row.experience_id in validation_ids)
        testing = tuple(evidence(row) for row in rows if row.experience_id in test_ids)
        validation_groups = sorted({row.group_id for row in validation_rows})
        if len(validation_groups) < calibration_group_count + 1:
            raise GaifiaError(
                "each task needs calibration groups plus a separate validation group"
            )
        calibration_groups = set(validation_groups[:calibration_group_count])
        calibration = tuple(evidence(row) for row in validation_rows
                            if row.group_id in calibration_groups)
        learner_validation = tuple(evidence(row) for row in validation_rows
                                   if row.group_id not in calibration_groups)
        if not training or not learner_validation or not testing:
            raise GaifiaError("each task needs train, validation and sealed test examples")
        tasks.append(FoundationalTask(
            task_id, procedure_id, domain, target_predicate, family,
            training, learner_validation,
        ))
        test_evidence[procedure_id] = testing
        calibration_evidence[procedure_id] = calibration
    if len({task.procedure_id for task in tasks}) != len(tasks):
        raise GaifiaError("foundational task procedure IDs must be unique")
    return FoundationalProviderParts(
        tuple(tasks), test_evidence, calibration_evidence,
    )


def build_held_out_acquisition_challenge(
    split_manifest: SplitManifest,
    normalized_rows: Iterable[bytes],
    *,
    calibration_group_count: int = 2,
) -> HeldOutAcquisitionChallenge:
    """Create a separately pinned held-out acquisition challenge from governed rows."""
    parts = build_foundational_provider_parts(
        split_manifest, normalized_rows,
        calibration_group_count=calibration_group_count,
    )
    return HeldOutAcquisitionChallenge(
        split_manifest, parts.tasks, parts.test_evidence,
    )


def _valid_variable_atom(value: object) -> bool:
    return (
        isinstance(value, Mapping)
        and isinstance(value.get("predicate"), str)
        and bool(value["predicate"].strip())
        and isinstance(value.get("arguments"), list)
        and 1 <= len(value["arguments"]) <= 4
        and all(
            isinstance(argument, Mapping)
            and isinstance(argument.get("name"), str) and argument["name"].strip()
            and isinstance(argument.get("type_name"), str) and argument["type_name"].strip()
            for argument in value["arguments"]
        )
        and isinstance(value.get("context", "default"), str)
        and bool(value.get("context", "default").strip())
    )


def build_compositional_transfer_challenge(
    split_manifest: SplitManifest,
    normalized_rows: Iterable[bytes],
    source_tasks: Iterable[FoundationalTask],
) -> CompositionalTransferChallenge:
    """Build a sealed cross-domain challenge from the exact target test split."""
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("compositional transfer adapter requires a verified target split")
    tasks = tuple(source_tasks)
    if not tasks or any(not isinstance(task, FoundationalTask) for task in tasks):
        raise GaifiaError("transfer adapter requires the typed D0 source procedures")
    task_by_procedure = {task.procedure_id: task for task in tasks}
    if len(task_by_procedure) != len(tasks):
        raise GaifiaError("D0 source procedure IDs must be unique")

    parsed = []
    for line in normalized_rows:
        outer, payload = _decode_normalized_row(line)
        if payload.get("task_type") != "compositional_transfer_case":
            raise GaifiaError("provider row is not a compositional transfer case")
        for key in ("experience_id", "group_id", "source_locator"):
            if not isinstance(outer.get(key), str) or not outer[key].strip():
                raise GaifiaError("transfer case requires provenance " + key)
        procedure_id = payload.get("source_procedure_id")
        source_domain = payload.get("source_domain_id")
        target_domain = payload.get("target_domain_id")
        target_context = payload.get("target_context")
        target_rule = payload.get("target_rule")
        expected = payload.get("expected")
        facts = payload.get("facts")
        if (not isinstance(procedure_id, str) or procedure_id not in task_by_procedure
                or not isinstance(source_domain, str) or not isinstance(target_domain, str)
                or not isinstance(target_context, str) or not target_context.strip()
                or type(expected) is not bool or not isinstance(facts, list) or not facts
                or not isinstance(target_rule, dict)):
            raise GaifiaError("transfer case has invalid typed fields")
        task = task_by_procedure[procedure_id]
        if source_domain != task.domain or target_domain != split_manifest.dataset_pin.domain:
            raise GaifiaError("transfer source or target domain differs from its reviewed dataset")
        if source_domain == target_domain:
            raise GaifiaError("transfer target domain must differ from the source")
        head = target_rule.get("head")
        body = target_rule.get("body")
        if not _valid_variable_atom(head) or not isinstance(body, list) or len(body) < 2:
            raise GaifiaError("transfer target rule must be an explicit compositional rule")
        if any(not _valid_variable_atom(atom) for atom in body):
            raise GaifiaError("transfer target rule body contains invalid variables")
        target_predicate = head["predicate"]
        fact_atoms = tuple(_transfer_ground_atom(row) for row in facts)
        if any(atom.predicate == target_predicate for atom in fact_atoms):
            raise GaifiaError("transfer facts leak the target predicate")
        parsed.append((
            outer["experience_id"], outer["group_id"], outer["source_locator"],
            procedure_id, source_domain, target_domain, target_context,
            target_rule, expected, fact_atoms,
        ))

    if not parsed:
        raise GaifiaError("compositional transfer provider stream is empty")
    experience_ids = [row[0] for row in parsed]
    if len(set(experience_ids)) != len(experience_ids) or set(experience_ids) != set(split_manifest.test_ids):
        raise GaifiaError("transfer provider rows must exactly cover the sealed target test split")
    id_to_group = dict(split_manifest.experience_groups)
    group_to_split = dict(split_manifest.group_assignments)
    grouped: dict[str, list[tuple]] = {}
    signatures: dict[str, str] = {}
    for row in parsed:
        (experience_id, group_id, locator, procedure_id, source_domain, target_domain,
         target_context, target_rule, expected, facts) = row
        if (id_to_group.get(experience_id) != group_id or group_to_split.get(group_id) != "test"):
            raise GaifiaError("transfer case group differs from sealed target split")
        signature = stable_digest({
            "source_domain": source_domain, "target_domain": target_domain,
            "target_context": target_context, "target_rule": target_rule,
        })
        previous = signatures.setdefault(procedure_id, signature)
        if previous != signature:
            raise GaifiaError("transfer cases disagree on procedure/domain/rule binding")
        grouped.setdefault(procedure_id, []).append(row)

    if set(grouped) != set(task_by_procedure):
        raise GaifiaError("transfer cases must cover every and only D0 source procedure")
    requests: dict[str, dict[str, object]] = {}
    for procedure_id, rows in grouped.items():
        if len(rows) < 2 or len({row[1] for row in rows}) < 2:
            raise GaifiaError("each transfer procedure requires two independent sealed groups")
        first = rows[0]
        requests[procedure_id] = {
            "source_domain_id": first[4],
            "target_domain_id": first[5],
            "target_context": first[6],
            "target_rule": dict(first[7]),
            "examples": [
                {
                    "case_id": row[0], "group_id": row[1],
                    "source_locator": row[2],
                    "facts": [
                        {
                            "predicate": atom.predicate,
                            "arguments": [
                                {"name": term.name, "type_name": term.type_name}
                                for term in atom.arguments
                            ],
                            "context": atom.context,
                        }
                        for atom in row[9]
                    ],
                    "expected": row[8],
                }
                for row in rows
            ],
        }
    return CompositionalTransferChallenge(split_manifest, requests)


__all__ = [
    "FoundationalProviderExample", "FoundationalProviderParts",
    "build_foundational_provider_parts", "parse_foundational_provider_row",
    "build_held_out_acquisition_challenge", "build_compositional_transfer_challenge",
]
