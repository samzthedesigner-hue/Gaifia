"""Bounded typed adapter for G42/G43 cross-domain transfer validation."""
from __future__ import annotations

from typing import Any, Mapping

from .analogical_transfer import TransferExample, validate_analogical_transfer
from .concept_alignment import discover_shared_relational_concept
from .core import Atom, ResourceBudget, Term, TermKind, stable_digest
from .reasoning import Rule


def _term(raw: Any, *, variable: bool) -> Term:
    if not isinstance(raw, Mapping):
        raise ValueError("transfer terms must be objects")
    name = raw.get("name")
    type_name = raw.get("type_name")
    if (not isinstance(name, str) or not name.strip() or len(name) > 128
            or not isinstance(type_name, str) or not type_name.strip()
            or len(type_name) > 128):
        raise ValueError("transfer term name and type_name are required")
    normalized_name = name.strip()
    # Normalize lowercase JSON variable names to the symbolic engine convention.
    if variable and not normalized_name[0].isupper():
        normalized_name = normalized_name[0].upper() + normalized_name[1:]
    return Term(normalized_name,
                kind=TermKind.VARIABLE if variable else TermKind.CONSTANT,
                type_name=type_name.strip())


def _atom(raw: Any, *, context: str, variable: bool) -> Atom:
    if not isinstance(raw, Mapping):
        raise ValueError("transfer atoms must be objects")
    predicate = raw.get("predicate")
    arguments = raw.get("arguments")
    if (not isinstance(predicate, str) or not predicate.strip() or len(predicate) > 128
            or not isinstance(arguments, list) or not 1 <= len(arguments) <= 8):
        raise ValueError("transfer atom predicate/arguments are invalid")
    return Atom(predicate.strip(),
                tuple(_term(item, variable=variable) for item in arguments),
                context)


def _rule(raw: Any, *, domain: str, context: str | None = None) -> Rule:
    if not isinstance(raw, Mapping):
        raise ValueError("transfer rules must be objects")
    rule_id = raw.get("rule_id")
    body = raw.get("body")
    if (not isinstance(rule_id, str) or not rule_id.strip() or len(rule_id) > 128
            or not isinstance(body, list) or not 1 <= len(body) <= 16):
        raise ValueError("transfer rule ID/body is invalid")
    atom_context = context if context is not None else domain
    head = _atom(raw.get("head"), context=atom_context, variable=True)
    return Rule(rule_id.strip(), head, tuple(
        _atom(item, context=atom_context, variable=True) for item in body
    ))


def run_phone_transfer_request(
    request: Mapping[str, Any], *, budget: ResourceBudget | None = None,
) -> dict[str, Any]:
    """Align two variable-only rules and validate projection on held-out target cases.

    This validates only the caller-designated cases. It does not promote a
    procedure, infer unseen rules, or certify dataset leakage/independence.
    """
    if not isinstance(request, Mapping):
        raise ValueError("transfer_request must be an object")
    source_domain = request.get("source_domain_id")
    target_domain = request.get("target_domain_id")
    target_context = request.get("target_context")
    source_id = request.get("source_id")
    revision = request.get("revision")
    license_id = request.get("license")
    if any(not isinstance(value, str) or not value.strip() or len(value) > 256
           for value in (source_domain, target_domain, target_context,
                         source_id, revision, license_id)):
        raise ValueError("transfer request requires source/target domains and pinned provenance")
    source_rule = _rule(request.get("source_rule"), domain=source_domain)
    target_rule = _rule(request.get("target_rule"), domain=target_domain, context=target_context)
    raw_examples = request.get("examples")
    if not isinstance(raw_examples, list) or not 2 <= len(raw_examples) <= 64:
        raise ValueError("transfer request requires 2..64 target cases")
    examples = []
    seen = set()
    for raw in raw_examples:
        if not isinstance(raw, Mapping):
            raise ValueError("transfer cases must be objects")
        case_id = raw.get("case_id")
        expected = raw.get("expected")
        facts = raw.get("facts")
        if (not isinstance(case_id, str) or not case_id.strip() or len(case_id) > 128
                or case_id in seen or not isinstance(expected, bool)
                or not isinstance(facts, list) or not 1 <= len(facts) <= 64):
            raise ValueError("transfer case ID, expected label, or facts are invalid")
        seen.add(case_id)
        examples.append(TransferExample(
            case_id.strip(),
            tuple(_atom(atom, context=target_context, variable=False) for atom in facts),
            expected,
        ))
    active_budget = budget or ResourceBudget(
        max_steps=20000, max_depth=64, max_candidates=512,
        max_records=10000, max_wall_seconds=5.0,
    )
    alignment = discover_shared_relational_concept(
        ((source_domain, source_rule), (target_domain, target_rule)),
        budget=active_budget,
    )
    report: dict[str, Any] = {
        "source_domain": source_domain, "target_domain": target_domain,
        "target_context": target_context, "source_id": source_id,
        "revision": revision, "license": license_id,
        "alignment_discovered": alignment.discovered,
        "domains_examined": alignment.domains_examined,
    }
    if not alignment.discovered:
        report.update({
            "status": "not_aligned", "validated": False,
            "reason": alignment.stop_reason or "no shared relational concept",
            "cases_examined": 0, "correct_cases": 0, "transfer_score": 0.0,
            "false_positive_ids": [], "false_negative_ids": [],
            "projected_rule": None,
        })
    else:
        result = validate_analogical_transfer(
            alignment, source_rule, source_domain_id=source_domain,
            target_domain_id=target_domain, target_context=target_context,
            examples=examples, budget=active_budget,
        )
        score = (result.correct_cases / result.cases_examined
                 if result.cases_examined else 0.0)
        projected = result.projected_rule
        projected_data = None
        if projected is not None:
            def term_data(term):
                return {"name": term.name, "type_name": term.type_name}
            def atom_data(atom):
                return {"predicate": atom.predicate,
                        "arguments": [term_data(term) for term in atom.arguments]}
            projected_data = {
                "rule_id": projected.rule_id,
                "head": atom_data(projected.head),
                "body": [atom_data(atom) for atom in projected.body],
                "context": target_context,
            }
        report.update({
            "status": "validated" if result.validated else "failed",
            "validated": result.validated,
            "reason": result.stop_reason,
            "cases_examined": result.cases_examined,
            "correct_cases": result.correct_cases,
            "transfer_score": score,
            "false_positive_ids": list(result.false_positive_ids),
            "false_negative_ids": list(result.false_negative_ids),
            "projected_rule": projected_data,
        })
    report["report_digest"] = stable_digest(report)
    report["promotion"] = "not_performed"
    return report


__all__ = ["run_phone_transfer_request"]
