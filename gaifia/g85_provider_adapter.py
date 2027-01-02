"""G85 adapter from governed provider rows into sealed D0 evidence.

Only explicit structured relational annotations are accepted. Provider text is
never parsed heuristically or promoted to evidence by this adapter.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Iterable, Mapping

from .core import stable_digest
from .g85_compositional_transfer import CompositionalTransferChallenge
from .g85_foundational_stage import HeldOutAcquisitionChallenge
from .g85_compositional_transfer import CompositionalTransferChallenge

from .core import Atom, GaifiaError, Term, TermKind
from .g56_data_governance import SplitManifest
from .g58_foundational_acquisition import FoundationalEvidence, FoundationalTask
from .g85_foundational_stage import HeldOutAcquisitionChallenge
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


def _atom(value: object) -> Atom:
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
        if not isinstance(item, str) or not item.strip():
            raise GaifiaError("provider evidence arguments must be non-empty ground constants")
        terms.append(Term(item.strip(), TermKind.CONSTANT))
    return Atom(predicate.strip(), tuple(terms), context)


def parse_foundational_provider_row(normalized_line: bytes) -> FoundationalProviderExample:
    """Parse one G77-G80 normalized JSONL row without inventing annotations."""
    try:
        outer = json.loads(normalized_line.decode("utf-8"))
        payload = json.loads(outer["content"])
    except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        raise GaifiaError("foundational provider row is not valid normalized JSONL") from exc
    if not isinstance(outer, dict) or not isinstance(payload, dict):
        raise GaifiaError("foundational provider row must contain an object payload")
    if payload.get("task_type") != "foundational_relational_example":
        raise GaifiaError("provider row is not a foundational relational example")
    domain = payload.get("domain")
    if not isinstance(domain, str) or not domain.strip():
        raise GaifiaError("foundational example domain is required")
    for key in ("task_id", "procedure_id", "target_predicate", "family"):
        if not isinstance(payload.get(key), str) or not payload[key].strip():
            raise GaifiaError("foundational example is missing " + key)
    facts = payload.get("facts")
    positive = payload.get("positive")
    negative = payload.get("negative")
    if not all(isinstance(rows, list) for rows in (facts, positive, negative)):
        raise GaifiaError("foundational facts and labels must be arrays")
    experience_id = outer.get("experience_id")
    group_id = outer.get("group_id")
    source_locator = outer.get("source_locator")
    if any(not isinstance(value, str) or not value.strip()
           for value in (experience_id, group_id, source_locator)):
        raise GaifiaError("provider row requires string experience, group and source locator IDs")
    return FoundationalProviderExample(
        experience_id, group_id, payload["task_id"], payload["procedure_id"],
        domain, payload["target_predicate"], payload["family"],
        tuple(_atom(row) for row in facts),
        tuple(_atom(row) for row in positive), tuple(_atom(row) for row in negative),
        source_locator,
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


@dataclass(frozen=True, slots=True)
class CompositionalTransferProviderExample:
    experience_id: str
    group_id: str
    task_id: str
    procedure_id: str
    source_domain_id: str
    target_domain_id: str
    target_context: str
    target_rule: Mapping[str, object]
    expected: bool
    facts: tuple[Atom, ...]
    source_locator: str

    def __post_init__(self) -> None:
        for name in ("experience_id", "group_id", "task_id", "procedure_id",
                     "source_domain_id", "target_domain_id", "target_context",
                     "source_locator"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(name + " must be non-empty")
        if self.source_domain_id == self.target_domain_id:
            raise GaifiaError("transfer source and target domains must differ")
        if type(self.expected) is not bool:
            raise GaifiaError("transfer expected value must be boolean")
        if not isinstance(self.target_rule, Mapping):
            raise GaifiaError("transfer target rule must be an explicit object")
        if any(not isinstance(atom, Atom) for atom in self.facts) or not self.facts:
            raise GaifiaError("transfer facts must be non-empty typed atoms")
        head = self.target_rule.get("head")
        body = self.target_rule.get("body")
        def valid_variable_atom(value):
            return (isinstance(value, Mapping)
                    and isinstance(value.get("predicate"), str)
                    and bool(value["predicate"].strip())
                    and isinstance(value.get("arguments"), list)
                    and 1 <= len(value["arguments"]) <= 4
                    and all(isinstance(argument, Mapping)
                            and isinstance(argument.get("name"), str)
                            and argument["name"].strip()
                            and isinstance(argument.get("type_name"), str)
                            and argument["type_name"].strip()
                            for argument in value["arguments"])
                    and isinstance(value.get("context", "default"), str)
                    and bool(value.get("context", "default").strip()))
        if (not valid_variable_atom(head) or not isinstance(body, list) or len(body) < 2
                or any(not valid_variable_atom(atom) for atom in body)
                or any(atom.predicate == head.get("predicate") for atom in self.facts)):
            raise GaifiaError("transfer target rule is malformed or leaks into facts")
        object.__setattr__(self, "target_rule", dict(self.target_rule))
        object.__setattr__(self, "facts", tuple(self.facts))


def parse_compositional_transfer_provider_row(
    normalized_line: bytes,
) -> CompositionalTransferProviderExample:
    """Parse one explicitly annotated transfer row from normalized provider JSONL."""
    if not isinstance(normalized_line, bytes):
        raise GaifiaError("transfer provider row must be normalized JSONL bytes")
    try:
        outer = json.loads(normalized_line.decode("utf-8"))
        payload = json.loads(outer["content"])
    except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
        raise GaifiaError("transfer provider row is not valid normalized JSONL") from exc
    if not isinstance(outer, dict) or not isinstance(payload, dict):
        raise GaifiaError("transfer provider row must contain an object payload")
    if payload.get("task_type") != "compositional_transfer_example":
        raise GaifiaError("provider row is not a compositional-transfer example")
    facts = payload.get("facts")
    if not isinstance(facts, list):
        raise GaifiaError("transfer facts must be an array")
    return CompositionalTransferProviderExample(
        str(outer.get("experience_id", "")), str(outer.get("group_id", "")),
        str(payload.get("task_id", "")), str(payload.get("procedure_id", "")),
        str(payload.get("source_domain_id", "")), str(payload.get("target_domain_id", "")),
        str(payload.get("target_context", "")), payload.get("target_rule", {}),
        payload.get("expected"), tuple(_atom(row) for row in facts),
        str(outer.get("source_locator", "")),
    )


def build_held_out_acquisition_challenge(
    split_manifest: SplitManifest, normalized_rows: Iterable[bytes],
    *, calibration_group_count: int = 2,
) -> HeldOutAcquisitionChallenge:
    """Build an independently pinned held-out acquisition challenge."""
    parts = build_foundational_provider_parts(
        split_manifest, normalized_rows, calibration_group_count=calibration_group_count,
    )
    return HeldOutAcquisitionChallenge(
        split_manifest, parts.tasks, parts.test_evidence,
    )


def build_compositional_transfer_challenge(
    split_manifest: SplitManifest,
    normalized_rows: Iterable[bytes],
    *,
    source_domain_id: str,
    required_procedure_ids: Iterable[str],
) -> CompositionalTransferChallenge:
    """Build sealed cross-domain transfer cases from a separate reviewed provider pin."""
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("transfer provider adapter requires a verified G56 split")
    if (not isinstance(source_domain_id, str) or not source_domain_id.strip()
            or source_domain_id == split_manifest.dataset_pin.domain):
        raise GaifiaError("transfer provider must pin a different target domain")
    required = tuple(required_procedure_ids)
    if not required or any(not isinstance(value, str) or not value.strip() for value in required):
        raise GaifiaError("transfer adapter requires the exact D0 procedure IDs")
    parsed = tuple(parse_compositional_transfer_provider_row(line) for line in normalized_rows)
    if not parsed:
        raise GaifiaError("transfer provider stream is empty")
    if len({row.experience_id for row in parsed}) != len(parsed):
        raise GaifiaError("transfer provider stream contains duplicate experience IDs")
    id_to_group = dict(split_manifest.experience_groups)
    assigned = set(split_manifest.training_ids + split_manifest.validation_ids
                   + split_manifest.test_ids)
    if {row.experience_id for row in parsed} != assigned:
        raise GaifiaError("transfer provider rows must exactly cover the frozen G56 split")
    if len(set(required)) != len(required):
        raise GaifiaError("D0 procedure IDs must be unique")
    test_ids = set(split_manifest.test_ids)
    grouped: dict[str, list[CompositionalTransferProviderExample]] = {}
    identity: dict[str, tuple[str, str, str, str, str]] = {}
    for row in parsed:
        if id_to_group.get(row.experience_id) != row.group_id:
            raise GaifiaError("transfer example group differs from the G56 manifest")
        if row.source_domain_id != source_domain_id:
            raise GaifiaError("transfer example source domain differs from the D0 source")
        if row.target_domain_id != split_manifest.dataset_pin.domain:
            raise GaifiaError("transfer example target domain differs from its pinned dataset")
        rule_digest = stable_digest(row.target_rule)
        current = (row.task_id, row.source_domain_id, row.target_domain_id,
                   row.target_context, rule_digest)
        previous = identity.setdefault(row.procedure_id, current)
        if previous != current:
            raise GaifiaError("transfer task contains inconsistent target-rule metadata")
        grouped.setdefault(row.procedure_id, []).append(row)
    if set(grouped) != set(required):
        raise GaifiaError("transfer provider procedures must exactly match the D0 learned procedures")
    requests = {}
    for procedure_id in sorted(grouped):
        rows = grouped[procedure_id]
        sealed = [row for row in rows if row.experience_id in test_ids]
        if len(sealed) < 2 or len({row.group_id for row in sealed}) < 2:
            raise GaifiaError("each transfer procedure needs two independent sealed target cases")
        first = rows[0]
        requests[procedure_id] = {
            "source_domain_id": first.source_domain_id,
            "target_domain_id": first.target_domain_id,
            "target_context": first.target_context,
            "target_rule": dict(first.target_rule),
            "examples": [
                {
                    "case_id": row.experience_id,
                    "group_id": row.group_id,
                    "expected": row.expected,
                    "facts": [
                        {
                            "predicate": atom.predicate,
                            "arguments": [term.name for term in atom.arguments],
                            "context": atom.context,
                        }
                        for atom in row.facts
                    ],
                }
                for row in sealed
            ],
        }
    return CompositionalTransferChallenge(split_manifest, requests)


def build_compositional_transfer_challenge(
    split_manifest: SplitManifest,
    normalized_rows: Iterable[bytes],
    source_tasks: Iterable[FoundationalTask],
) -> CompositionalTransferChallenge:
    """Build a sealed cross-domain challenge from target-dataset test rows only."""
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("compositional transfer adapter requires a verified target split")
    source_rows = tuple(source_tasks)
    if (not source_rows
            or any(not isinstance(task, FoundationalTask) for task in source_rows)
            or len({task.procedure_id for task in source_rows}) != len(source_rows)):
        raise GaifiaError("transfer challenge requires unique typed source procedures")
    source_by_procedure = {task.procedure_id: task for task in source_rows}
    parsed = []
    for line in normalized_rows:
        try:
            outer = json.loads(line.decode("utf-8"))
            payload = json.loads(outer["content"])
        except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
            raise GaifiaError("transfer provider row is not valid normalized JSONL") from exc
        if not isinstance(outer, dict) or not isinstance(payload, dict):
            raise GaifiaError("transfer provider row must contain objects")
        if payload.get("task_type") != "compositional_transfer_example":
            raise GaifiaError("provider row is not a compositional transfer case")
        experience_id, group_id, locator = (
            outer.get("experience_id"), outer.get("group_id"), outer.get("source_locator")
        )
        if any(not isinstance(value, str) or not value.strip()
               for value in (experience_id, group_id, locator)):
            raise GaifiaError("transfer case requires provenance identifiers")
        if (not isinstance(payload.get("source_procedure_id"), str)
                or not payload["source_procedure_id"].strip()
                or not isinstance(payload.get("source_domain_id"), str)
                or not isinstance(payload.get("target_domain_id"), str)
                or not isinstance(payload.get("target_context"), str)
                or not isinstance(payload.get("target_rule"), dict)
                or not isinstance(payload.get("expected"), bool)
                or not isinstance(payload.get("facts"), list) or not payload["facts"]):
            raise GaifiaError("transfer case has invalid typed fields")
        if payload["target_domain_id"] != split_manifest.dataset_pin.domain:
            raise GaifiaError("transfer case domain differs from pinned target dataset")
        facts = []
        for fact in payload["facts"]:
            if (not isinstance(fact, dict) or not isinstance(fact.get("predicate"), str)
                    or not isinstance(fact.get("arguments"), list) or not fact["arguments"]):
                raise GaifiaError("transfer case fact is malformed")
            arguments = []
            for value in fact["arguments"]:
                if not isinstance(value, str) or not value.strip():
                    raise GaifiaError("transfer fact arguments must be ground constants")
                arguments.append({"name": value.strip(), "type_name": "entity"})
            facts.append({"predicate": fact["predicate"], "arguments": arguments})
        parsed.append((experience_id, group_id, locator, payload, facts))
    if not parsed:
        raise GaifiaError("compositional transfer provider stream is empty")
    ids = [row[0] for row in parsed]
    if len(set(ids)) != len(ids) or set(ids) != set(split_manifest.test_ids):
        raise GaifiaError("transfer provider rows must exactly cover the sealed target test split")
    id_to_group = dict(split_manifest.experience_groups)
    group_to_split = dict(split_manifest.group_assignments)
    requests: dict[str, dict[str, object]] = {}
    seen_groups: dict[str, set[str]] = {}
    for experience_id, group_id, locator, payload, facts in parsed:
        if (id_to_group.get(experience_id) != group_id
                or group_to_split.get(group_id) != "test"):
            raise GaifiaError("transfer case group differs from sealed target split")
        procedure_id = payload["source_procedure_id"]
        source_task = source_by_procedure.get(procedure_id)
        if source_task is None or payload["source_domain_id"] != source_task.domain:
            raise GaifiaError("transfer case does not bind to an acquired source procedure/domain")
        signature = (
            payload["source_domain_id"], payload["target_domain_id"],
            payload["target_context"], json.dumps(payload["target_rule"], sort_keys=True),
        )
        request = requests.setdefault(procedure_id, {
            "source_domain_id": signature[0], "target_domain_id": signature[1],
            "target_context": signature[2], "target_rule": payload["target_rule"],
            "examples": [],
        })
        existing = (
            request["source_domain_id"], request["target_domain_id"],
            request["target_context"], json.dumps(request["target_rule"], sort_keys=True),
        )
        if signature != existing:
            raise GaifiaError("transfer cases disagree on procedure/domain/rule binding")
        request["examples"].append({
            "case_id": experience_id, "group_id": group_id,
            "source_locator": locator, "facts": facts, "expected": payload["expected"],
        })
        seen_groups.setdefault(procedure_id, set()).add(group_id)
    if set(requests) != set(source_by_procedure):
        raise GaifiaError("transfer cases must cover every acquired source procedure exactly")
    if any(len(groups) < 2 for groups in seen_groups.values()):
        raise GaifiaError("each transfer procedure requires two independent sealed groups")
    return CompositionalTransferChallenge(split_manifest, requests)


def build_foundational_provider_parts(
    split_manifest: SplitManifest,
    normalized_rows: Iterable[bytes],
    *,
    calibration_group_count: int = 2,
) -> FoundationalProviderParts:
    """Build G58 tasks plus disjoint G59 test/calibration evidence from a G56 split.

    Calibration groups are selected deterministically from validation groups;
    at least one other validation group must remain for learner validation.
    """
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
    group_to_split = dict(split_manifest.group_assignments)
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
    train_ids, validation_ids, test_ids = (
        set(split_manifest.training_ids), set(split_manifest.validation_ids),
        set(split_manifest.test_ids),
    )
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
    """Build a separate G85 held-out acquisition challenge from reviewed rows."""
    parts = build_foundational_provider_parts(
        split_manifest, normalized_rows,
        calibration_group_count=calibration_group_count,
    )
    return HeldOutAcquisitionChallenge(
        split_manifest, parts.tasks, parts.test_evidence,
    )


def build_compositional_transfer_challenge(
    split_manifest: SplitManifest,
    normalized_rows: Iterable[bytes],
    source_tasks: Iterable[FoundationalTask],
) -> CompositionalTransferChallenge:
    """Build a sealed cross-domain transfer challenge from reviewed test rows."""
    if not isinstance(split_manifest, SplitManifest) or not split_manifest.verify():
        raise GaifiaError("transfer adapter requires a verified G56 split manifest")
    tasks = tuple(source_tasks)
    if not tasks or any(not isinstance(task, FoundationalTask) for task in tasks):
        raise GaifiaError("transfer adapter requires the actual acquired source tasks")
    if len({task.procedure_id for task in tasks}) != len(tasks):
        raise GaifiaError("transfer source procedure IDs must be unique")
    expected_procedures = {task.procedure_id: task.domain for task in tasks}
    id_to_group = dict(split_manifest.experience_groups)
    rows_by_procedure: dict[str, list[dict]] = {}
    identities: dict[str, tuple[str, str, str, str]] = {}
    rules: dict[str, Mapping] = {}
    seen_ids: set[str] = set()
    for line in normalized_rows:
        try:
            outer = json.loads(line.decode("utf-8"))
            payload = json.loads(outer["content"])
        except (UnicodeDecodeError, ValueError, KeyError, TypeError) as exc:
            raise GaifiaError("transfer provider row is not valid normalized JSONL") from exc
        if not isinstance(outer, dict) or not isinstance(payload, dict):
            raise GaifiaError("transfer provider row must contain an object payload")
        if payload.get("task_type") != "compositional_transfer_case":
            raise GaifiaError("provider row is not a compositional-transfer case")
        case_id = outer.get("experience_id")
        group_id = outer.get("group_id")
        if (not isinstance(case_id, str) or case_id not in split_manifest.test_ids
                or case_id in seen_ids or not isinstance(group_id, str)
                or id_to_group.get(case_id) != group_id
                or dict(split_manifest.group_assignments).get(group_id) != "test"):
            raise GaifiaError("transfer case is not bound to the frozen sealed test split")
        procedure_id = payload.get("procedure_id")
        if procedure_id not in expected_procedures:
            raise GaifiaError("transfer case references an unknown source procedure")
        source_domain = payload.get("source_domain_id")
        target_domain = payload.get("target_domain_id")
        target_context = payload.get("target_context")
        target_rule = payload.get("target_rule")
        expected = payload.get("expected")
        facts = payload.get("facts")
        if (source_domain != expected_procedures[procedure_id]
                or target_domain != split_manifest.dataset_pin.domain
                or target_domain == source_domain
                or not isinstance(target_context, str) or not target_context.strip()
                or not isinstance(target_rule, Mapping)
                or type(expected) is not bool
                or not isinstance(facts, list) or not facts):
            raise GaifiaError("transfer case domains, target rule, label or facts are invalid")
        identity = (source_domain, target_domain, target_context,
                    stable_digest(target_rule))
        previous = identities.setdefault(procedure_id, identity)
        if previous != identity:
            raise GaifiaError("transfer cases disagree on their procedure's target rule or domain")
        rules.setdefault(procedure_id, target_rule)
        rows_by_procedure.setdefault(procedure_id, []).append({
            "case_id": case_id, "group_id": group_id,
            "expected": expected, "facts": facts,
        })
        seen_ids.add(case_id)
    if seen_ids != set(split_manifest.test_ids):
        raise GaifiaError("transfer provider rows must exactly cover the frozen sealed test IDs")
    requests = {}
    for procedure_id, source_domain in expected_procedures.items():
        examples = rows_by_procedure.get(procedure_id, [])
        groups = {row["group_id"] for row in examples}
        if len(examples) < 2 or len(groups) < 2:
            raise GaifiaError("each transfer procedure needs at least two independent sealed cases")
        identity = identities[procedure_id]
        requests[procedure_id] = {
            "source_domain_id": identity[0],
            "target_domain_id": identity[1],
            "target_context": identity[2],
            "target_rule": rules[procedure_id],
            "examples": examples,
        }
    return CompositionalTransferChallenge(split_manifest, requests)


__all__ = [
    "FoundationalProviderExample", "FoundationalProviderParts",
    "build_foundational_provider_parts", "build_held_out_acquisition_challenge",
    "build_compositional_transfer_challenge",
    "parse_foundational_provider_row",
]
