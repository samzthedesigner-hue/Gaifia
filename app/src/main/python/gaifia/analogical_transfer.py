"""G43: evidence-tested projection of a relational rule across aligned domains."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .concept_alignment import ConceptAlignmentResult, DomainAlignment, _canonical_rule
from .core import Atom, GaifiaError, ResourceBudget, Term, TermKind
from .reasoning import Rule, infer


@dataclass(frozen=True, slots=True)
class TransferExample:
    """One caller-designated target-domain held-out case."""
    case_id: str
    facts: tuple[Atom, ...]
    expected: bool

    def __post_init__(self) -> None:
        if not self.case_id.strip():
            raise GaifiaError("transfer example requires a case ID")
        if not isinstance(self.expected, bool):
            raise GaifiaError("transfer expectation must be boolean")
        if not isinstance(self.facts, tuple):
            object.__setattr__(self, "facts", tuple(self.facts))


@dataclass(frozen=True, slots=True)
class AnalogicalTransferResult:
    projected_rule: Rule | None
    complete: bool
    cases_examined: int
    correct_cases: int
    false_positive_ids: tuple[str, ...]
    false_negative_ids: tuple[str, ...]
    stop_reason: str | None = None

    @property
    def validated(self) -> bool:
        return (self.complete and self.cases_examined > 0
                and not self.false_positive_ids and not self.false_negative_ids)


def _find_alignment(result: ConceptAlignmentResult, domain_id: str) -> DomainAlignment:
    if not result.complete or result.concept is None:
        raise GaifiaError("a complete discovered G42 concept is required")
    matches = [row for row in result.concept.alignments if row.domain_id == domain_id]
    if len(matches) != 1:
        raise GaifiaError(f"domain is not uniquely represented in alignment: {domain_id}")
    return matches[0]


def _project_rule(
    source_rule: Rule,
    source: DomainAlignment,
    target: DomainAlignment,
    target_context: str,
) -> Rule:
    if (source_rule.rule_id != source.rule_id
            or source_rule.head.predicate != source.head_predicate
            or tuple(atom.predicate for atom in source_rule.body) != source.body_predicates):
        raise GaifiaError("source rule does not match its G42 alignment record")

    signature, source_types = _canonical_rule(source_rule)
    source_role_by_type = dict(source_types)
    target_type_by_role = {role: type_name for type_name, role in target.type_mapping}
    if set(source_role_by_type.values()) != set(target_type_by_role):
        raise GaifiaError("source and target type-role mappings are incompatible")
    if len(target.body_predicates) != len(source_rule.body):
        raise GaifiaError("target body predicate count does not match source rule")

    def project_term(term: Term) -> Term:
        if term.kind is not TermKind.VARIABLE:
            raise GaifiaError("G43 projection currently supports variable-only rules")
        role = source_role_by_type.get(term.type_name)
        target_type = target_type_by_role.get(role)
        if target_type is None:
            raise GaifiaError("target alignment has no type for a source variable role")
        return Term(term.name, kind=TermKind.VARIABLE, type_name=target_type)

    head = Atom(target.head_predicate,
                tuple(project_term(term) for term in source_rule.head.arguments),
                target_context)
    body = tuple(
        Atom(target.body_predicates[index],
             tuple(project_term(term) for term in atom.arguments), target_context)
        for index, atom in enumerate(source_rule.body)
    )
    return Rule(f"g43:{source_rule.rule_id}:{target.domain_id}", head, body)


def validate_analogical_transfer(
    alignment: ConceptAlignmentResult,
    source_rule: Rule,
    *,
    source_domain_id: str,
    target_domain_id: str,
    target_context: str,
    examples: Iterable[TransferExample],
    budget: ResourceBudget | None = None,
) -> AnalogicalTransferResult:
    """Project a source rule and test it against caller-designated target cases.

    Each example is evaluated independently. A case is positive only when the
    projected rule derives the target head relation from that case's body facts.
    This validates the supplied cases only; the caller is responsible for their
    provenance and held-out independence.
    """
    if not source_domain_id.strip() or not target_domain_id.strip():
        raise GaifiaError("source and target domain IDs are required")
    if source_domain_id == target_domain_id:
        raise GaifiaError("analogical transfer requires distinct domains")
    if not target_context.strip():
        raise GaifiaError("target context is required")
    rows = tuple(examples)
    if not rows:
        raise GaifiaError("at least one target-domain case is required")
    ids = [row.case_id for row in rows]
    if len(ids) != len(set(ids)):
        raise GaifiaError("transfer case IDs must be unique")
    if not any(row.expected for row in rows) or not any(not row.expected for row in rows):
        raise GaifiaError("target validation requires positive and negative cases")

    source = _find_alignment(alignment, source_domain_id)
    target = _find_alignment(alignment, target_domain_id)
    source_signature, _ = _canonical_rule(source_rule)
    if source_signature != alignment.concept.structural_signature:
        raise GaifiaError("source rule structure differs from the aligned concept")
    projected = _project_rule(source_rule, source, target, target_context)

    active_budget = budget or ResourceBudget()
    false_positive, false_negative = [], []
    correct, examined = 0, 0
    for example in rows:
        if any(atom.context != target_context for atom in example.facts):
            raise GaifiaError("all target case facts must use the declared target context")
        if any(atom.predicate == projected.head.predicate for atom in example.facts):
            raise GaifiaError("target labels must not be included in case input facts")
        result = infer(example.facts, (projected,), budget=active_budget)
        if not result.complete:
            return AnalogicalTransferResult(
                projected, False, examined, correct, tuple(false_positive),
                tuple(false_negative), result.stop_reason or "inference incomplete")
        predicted = any(
            atom.predicate == projected.head.predicate
            and atom.context == target_context
            for atom in result.facts
        )
        examined += 1
        if predicted == example.expected:
            correct += 1
        elif predicted:
            false_positive.append(example.case_id)
        else:
            false_negative.append(example.case_id)

    return AnalogicalTransferResult(
        projected, True, examined, correct, tuple(false_positive),
        tuple(false_negative),
        None if not false_positive and not false_negative
        else "projected rule failed target-domain held-out cases")


__all__ = [
    "AnalogicalTransferResult", "TransferExample", "validate_analogical_transfer",
]
