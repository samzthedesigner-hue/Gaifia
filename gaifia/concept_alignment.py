"G42: cross-domain relational concept alignment."
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable
import hashlib
from .core import BudgetExceeded, ResourceBudget, TermKind
from .reasoning import Rule

@dataclass(frozen=True, slots=True)
class PredicateRole:
    position: int
    arity: int
    is_head: bool

@dataclass(frozen=True, slots=True)
class DomainAlignment:
    domain_id: str
    rule_id: str
    head_predicate: str
    body_predicates: tuple[str, ...]
    type_mapping: tuple[tuple[str, str], ...]

@dataclass(frozen=True, slots=True)
class RelationalConcept:
    concept_id: str
    structural_signature: tuple
    predicate_roles: tuple[PredicateRole, ...]
    variable_roles: tuple[int, ...]
    alignments: tuple[DomainAlignment, ...]

@dataclass(frozen=True, slots=True)
class ConceptAlignmentResult:
    concept: RelationalConcept | None
    complete: bool
    domains_examined: int
    stop_reason: str | None = None
    @property
    def discovered(self) -> bool:
        return self.complete and self.concept is not None

def _canonical_rule(rule: Rule):
    variable_ids = {}
    type_ids = {}
    type_mapping = []
    def shape(term):
        if term.kind is not TermKind.VARIABLE:
            raise ValueError("G42 aligns variable-only rules; constants are unsupported")
        if term.name not in variable_ids:
            variable_ids[term.name] = len(variable_ids)
        if term.type_name not in type_ids:
            type_ids[term.type_name] = len(type_ids)
            type_mapping.append((term.type_name, f"type_role_{type_ids[term.type_name]}"))
        return ("v", variable_ids[term.name], type_ids[term.type_name])
    head = tuple(shape(t) for t in rule.head.arguments)
    body = tuple((len(a.arguments), tuple(shape(t) for t in a.arguments)) for a in rule.body)
    return (len(head), head, body), tuple(type_mapping)

def discover_shared_relational_concept(
    domain_rules: Iterable[tuple[str, Rule]], *, min_domains: int = 2,
    budget: ResourceBudget | None = None,
) -> ConceptAlignmentResult:
    if min_domains < 2:
        raise ValueError("min_domains must be at least two")
    rows = tuple(domain_rules)
    if len(rows) < min_domains:
        return ConceptAlignmentResult(None, True, len(rows), "insufficient independent domains")
    ids = [domain for domain, _ in rows]
    if any(not isinstance(d, str) or not d.strip() for d in ids):
        raise ValueError("domain IDs must be non-empty strings")
    if len(set(ids)) != len(ids):
        raise ValueError("each domain may contribute exactly one rule")
    shared = budget or ResourceBudget()
    signatures, mappings = [], []
    try:
        for domain, rule in rows:
            shared.consume_candidate()
            signature, types = _canonical_rule(rule)
            signatures.append(signature)
            mappings.append((domain, rule, types))
    except BudgetExceeded as exc:
        return ConceptAlignmentResult(None, False, len(signatures), str(exc))
    if any(s != signatures[0] for s in signatures[1:]):
        return ConceptAlignmentResult(None, True, len(rows), "relational structures do not align")
    first = rows[0][1]
    roles = (PredicateRole(0, len(first.head.arguments), True),) + tuple(
        PredicateRole(i + 1, len(atom.arguments), False)
        for i, atom in enumerate(first.body)
    )
    variable_ids = {item[1] for item in signatures[0][1]}
    for _, terms in signatures[0][2]:
        variable_ids.update(item[1] for item in terms)
    variable_count = len(variable_ids)
    alignments = tuple(DomainAlignment(
        domain, rule.rule_id, rule.head.predicate,
        tuple(atom.predicate for atom in rule.body), types
    ) for domain, rule, types in mappings)
    digest = hashlib.sha256(repr(signatures[0]).encode("utf-8")).hexdigest()[:16]
    concept = RelationalConcept(
        f"g42_relational_concept_{digest}", signatures[0], roles,
        tuple(range(variable_count)), alignments
    )
    return ConceptAlignmentResult(concept, True, len(rows))

__all__ = ["ConceptAlignmentResult", "DomainAlignment", "PredicateRole",
           "RelationalConcept", "discover_shared_relational_concept"]
