"""G85 independent cross-domain compositional transfer qualification."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from .core import GaifiaError, RecordStatus, ResourceBudget, stable_digest
from .g56_data_governance import SplitManifest
from .g58_foundational_acquisition import FoundationalEvidence, FoundationalTask
from .persistent_store import PersistentCognitiveStore


@dataclass(frozen=True, slots=True)
class CompositionalTransferChallenge:
    split_manifest: SplitManifest
    requests: Mapping[str, Mapping[str, object]]


@dataclass(frozen=True, slots=True)
class CompositionalTransferResult:
    dataset_id: str
    dataset_version: str
    split_manifest_digest: str
    procedures_evaluated: int
    cases_examined: int
    correct_cases: int
    independent_groups: int
    score: float
    passed: bool
    reasons: tuple[str, ...]
    report_digest: str


def evaluate_compositional_transfer(
    store: PersistentCognitiveStore,
    source_split: SplitManifest,
    tasks: tuple[FoundationalTask, ...],
    source_test_evidence: Mapping[str, tuple[FoundationalEvidence, ...]],
    calibration_evidence: Mapping[str, tuple[FoundationalEvidence, ...]],
    challenge: CompositionalTransferChallenge,
    *,
    excluded_entities: set[str] | None = None,
    budget: ResourceBudget | None = None,
) -> CompositionalTransferResult:
    """Project acquired rules into a separately pinned domain and test sealed cases."""
    if not isinstance(challenge, CompositionalTransferChallenge):
        raise GaifiaError("compositional transfer requires a typed challenge bundle")
    split = challenge.split_manifest
    if not isinstance(split, SplitManifest) or not split.verify():
        raise GaifiaError("compositional transfer requires a verified target split")
    if split.dataset_pin.dataset_id == source_split.dataset_pin.dataset_id:
        raise GaifiaError("compositional transfer must use a separate target dataset")
    if any(task.domain != source_split.dataset_pin.domain for task in tasks):
        raise GaifiaError("source task domain differs from its pinned source dataset domain")
    requests = dict(challenge.requests)
    if set(requests) != {task.procedure_id for task in tasks}:
        raise GaifiaError("transfer requests must match every acquired D0 procedure")

    excluded = set(excluded_entities or ())
    for task in tasks:
        for row in task.training + task.validation:
            excluded.update(term.name for atom in row.facts + row.positive + row.negative
                            for term in atom.arguments)
    for rows in source_test_evidence.values():
        for row in rows:
            excluded.update(term.name for atom in row.facts + row.positive + row.negative
                            for term in atom.arguments)
    for rows in calibration_evidence.values():
        for row in rows:
            excluded.update(term.name for atom in row.facts + row.positive + row.negative
                            for term in atom.arguments)

    id_to_group = dict(split.experience_groups)
    group_to_split = dict(split.group_assignments)
    seen_cases: set[str] = set()
    seen_groups: set[str] = set()
    target_entities: set[str] = set()
    procedures_evaluated = cases_examined = correct_cases = 0
    reasons: list[str] = []
    report_digests: list[str] = []

    from .phone_transfer import run_phone_transfer_request
    from .procedure_lifecycle import RelationalRuleAdapter

    for task in tasks:
        request = requests[task.procedure_id]
        if not isinstance(request, Mapping):
            reasons.append(task.task_id + ":transfer request is not an object")
            continue
        source_domain = request.get("source_domain_id")
        target_domain = request.get("target_domain_id")
        target_context = request.get("target_context")
        target_rule = request.get("target_rule")
        examples = request.get("examples")
        if source_domain != task.domain or source_domain != source_split.dataset_pin.domain:
            reasons.append(task.task_id + ":source domain differs from the task or pinned source dataset domain")
            continue
        if not isinstance(target_domain, str) or target_domain == source_domain:
            reasons.append(task.task_id + ":source and target domains are invalid")
            continue
        if target_domain != split.dataset_pin.domain:
            reasons.append(task.task_id + ":target domain differs from the pinned target dataset domain")
            continue
        if not isinstance(target_context, str) or not target_context.strip():
            reasons.append(task.task_id + ":target context is missing")
            continue
        if (not isinstance(target_rule, Mapping)
                or not isinstance(target_rule.get("head"), Mapping)
                or not isinstance(target_rule.get("body"), list)
                or len(target_rule["body"]) < 2):
            reasons.append(task.task_id + ":target rule is not a compositional rule")
            continue
        if not isinstance(examples, list) or len(examples) < 2:
            reasons.append(task.task_id + ":at least two sealed target cases are required")
            continue

        procedure = store.get(task.procedure_id)
        if (procedure is None or procedure.kind != "procedure"
                or procedure.status is not RecordStatus.ACTIVE
                or procedure.provenance.source_id != source_split.dataset_pin.dataset_id
                or procedure.provenance.revision != source_split.dataset_pin.version
                or procedure.payload.get("lifecycle") != "active"
                or procedure.payload.get("validation", {}).get("passed") is not True):
            reasons.append(task.task_id + ":source procedure is not active and validated")
            continue
        try:
            learned_rule = RelationalRuleAdapter.decode_rule(procedure.payload.get("program"))
            source_rule = RelationalRuleAdapter.encode_rule(learned_rule)
        except GaifiaError as exc:
            reasons.append(task.task_id + ":source rule cannot be decoded: " + str(exc))
            continue
        if target_rule["head"].get("predicate") == source_rule["head"]["predicate"]:
            reasons.append(task.task_id + ":target rule must use a new domain predicate")
            continue

        task_groups: set[str] = set()
        valid = True
        for example in examples:
            if not isinstance(example, Mapping):
                valid = False
                break
            case_id, group_id, facts = (
                example.get("case_id"), example.get("group_id"), example.get("facts")
            )
            if (not isinstance(case_id, str) or case_id not in split.test_ids
                    or not isinstance(group_id, str)
                    or id_to_group.get(case_id) != group_id
                    or group_to_split.get(group_id) != "test"
                    or case_id in seen_cases
                    or not isinstance(facts, list) or not facts):
                valid = False
                break
            seen_cases.add(case_id)
            seen_groups.add(group_id)
            task_groups.add(group_id)
            for fact in facts:
                if not isinstance(fact, Mapping) or not isinstance(fact.get("arguments"), list):
                    valid = False
                    break
                for argument in fact["arguments"]:
                    if not isinstance(argument, Mapping) or not isinstance(argument.get("name"), str):
                        valid = False
                        break
                    target_entities.add(argument["name"])
        if not valid:
            reasons.append(task.task_id + ":target cases are not bound to the sealed transfer test split")
            continue
        if len(task_groups) < 2:
            reasons.append(task.task_id + ":target cases require two independent source groups")
            continue
        if excluded & target_entities:
            reasons.append(task.task_id + ":target entities overlap prior acquisition or evaluation")
            continue

        payload = {
            "source_domain_id": source_domain,
            "target_domain_id": target_domain,
            "target_context": target_context,
            "source_id": split.dataset_pin.dataset_id,
            "revision": split.dataset_pin.version,
            "license": split.dataset_pin.license_id,
            "source_rule": source_rule,
            "target_rule": target_rule,
            "examples": examples,
        }
        try:
            result = run_phone_transfer_request(payload, budget=budget)
        except (GaifiaError, ValueError) as exc:
            reasons.append(task.task_id + ":transfer evaluator rejected the request: " + str(exc))
            continue
        procedures_evaluated += 1
        cases_examined += int(result.get("cases_examined", 0))
        correct_cases += int(result.get("correct_cases", 0))
        report_digests.append(result["report_digest"])
        if not result.get("validated"):
            reasons.append(task.task_id + ":cross-domain projection did not validate")

    if len(seen_groups) < 2:
        reasons.append("transfer evaluation requires at least two independent target groups")
    if excluded & target_entities:
        reasons.append("transfer target entities overlap earlier D0 evidence")
    score = correct_cases / cases_examined if cases_examined else 0.0
    if procedures_evaluated != len(tasks):
        reasons.append("transfer evaluation did not cover every acquired procedure")
    if score < 0.95:
        reasons.append("compositional transfer score below threshold")
    payload = {
        "dataset_id": split.dataset_pin.dataset_id,
        "dataset_version": split.dataset_pin.version,
        "split_manifest_digest": split.digest,
        "procedures_evaluated": procedures_evaluated,
        "cases_examined": cases_examined,
        "correct_cases": correct_cases,
        "independent_groups": len(seen_groups),
        "score": score,
        "transfer_report_digests": report_digests,
        "reasons": reasons,
    }
    return CompositionalTransferResult(
        split.dataset_pin.dataset_id, split.dataset_pin.version, split.digest,
        procedures_evaluated, cases_examined, correct_cases, len(seen_groups),
        score, not reasons, tuple(reasons), stable_digest(payload),
    )


__all__ = [
    "CompositionalTransferChallenge", "CompositionalTransferResult",
    "evaluate_compositional_transfer",
]
