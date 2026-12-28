"""G17: shared, representation-independent lifecycle for bounded procedures.

The envelope and lifecycle are shared; each adapter retains its own grammar,
validator and executor. Payloads are structured data, never host-language code.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, Iterable

from .core import (
    Atom, CognitiveRecord, GaifiaError, Provenance, RecordStatus, ResourceBudget,
)
from .persistent_store import PersistentCognitiveStore
from .reasoning import Rule, infer


@dataclass(frozen=True, slots=True)
class Validation:
    passed: bool
    evidence: dict[str, Any]
    reason: str


class ProcedureAdapter(Protocol):
    domain: str
    grammar_version: int

    def validate(self, payload: object, evidence: dict[str, Any],
                 budget: ResourceBudget) -> Validation: ...
    def execute(self, payload: object, inputs: dict[str, Any],
                budget: ResourceBudget) -> Any: ...


class ProcedureRegistry:
    """Closed registry: adapters are registered explicitly, never imported dynamically."""
    def __init__(self) -> None:
        self._adapters: dict[str, ProcedureAdapter] = {}

    def register(self, adapter: ProcedureAdapter) -> None:
        if not adapter.domain or adapter.domain in self._adapters:
            raise GaifiaError("invalid or duplicate procedure domain")
        self._adapters[adapter.domain] = adapter

    def get(self, domain: str) -> ProcedureAdapter:
        adapter = self._adapters.get(domain)
        if adapter is None:
            raise GaifiaError("unknown procedure domain")
        return adapter



class ArithmeticExpressionAdapter:
    """G14 arithmetic grammar adapter; keeps G14's bounded evaluator semantics."""
    domain = "arithmetic"
    grammar_version = 1

    def validate(self, payload: object, evidence: dict[str, Any],
                 budget: ResourceBudget) -> Validation:
        from .arithmetic_induction import ArithmeticExample, evaluate
        from .procedure_memory import _decode
        expression = _decode(payload)
        examples = evidence.get("validation_examples")
        if not isinstance(examples, list) or not examples:
            raise GaifiaError("arithmetic held-out validation examples are required")
        maximum = evidence.get("max_abs_value", 1_000_000)
        if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 0:
            raise GaifiaError("invalid arithmetic evaluator limit")
        checked = 0
        for item in examples:
            if not isinstance(item, dict) or set(item) != {"x", "y", "output"}:
                raise GaifiaError("malformed arithmetic validation example")
            budget.consume_steps()
            predicted = evaluate(expression, item["x"], item["y"],
                                 max_abs_value=maximum)
            checked += 1
            if predicted != item["output"]:
                return Validation(False, {"checked": checked},
                                  "held-out arithmetic validation failed")
        return Validation(True, {"checked": checked},
                          "held-out arithmetic validation passed")

    def execute(self, payload: object, inputs: dict[str, Any],
                budget: ResourceBudget) -> int:
        from .arithmetic_induction import evaluate
        from .procedure_memory import _decode
        if not isinstance(inputs, dict) or "x" not in inputs or "y" not in inputs:
            raise GaifiaError("arithmetic execution requires x and y")
        budget.consume_steps()
        maximum = inputs.get("max_abs_value", 1_000_000)
        return evaluate(_decode(payload), inputs["x"], inputs["y"],
                        max_abs_value=maximum)


class NaryExpressionAdapter:
    """G28 indexed-variable expression grammar adapter."""
    domain = "nary_integer_expression"
    grammar_version = 1

    @staticmethod
    def encode(expression) -> dict:
        if expression.op in {"var", "const"}:
            return {"op": expression.op, "value": expression.value}
        return {"op": expression.op,
                "left": NaryExpressionAdapter.encode(expression.left),
                "right": NaryExpressionAdapter.encode(expression.right)}

    @staticmethod
    def decode(payload: object):
        from .g28_nary_induction import NExpr
        if not isinstance(payload, dict) or not isinstance(payload.get("op"), str):
            raise GaifiaError("malformed n-ary expression payload")
        op = payload["op"]
        if op in {"var", "const"}:
            if set(payload) != {"op", "value"}:
                raise GaifiaError("malformed n-ary terminal payload")
            return NExpr(op, payload["value"])
        if set(payload) != {"op", "left", "right"}:
            raise GaifiaError("malformed n-ary operation payload")
        return NExpr(op, left=NaryExpressionAdapter.decode(payload["left"]),
                     right=NaryExpressionAdapter.decode(payload["right"]))

    def validate(self, payload: object, evidence: dict[str, Any],
                 budget: ResourceBudget) -> Validation:
        from .g28_nary_induction import evaluate_nary
        expression = self.decode(payload)
        examples = evidence.get("validation_examples")
        maximum = evidence.get("max_abs_value", 1_000_000)
        if not isinstance(examples, list) or not examples:
            raise GaifiaError("n-ary held-out validation examples are required")
        if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 0:
            raise GaifiaError("invalid n-ary evaluator limit")
        checked = 0
        for item in examples:
            if not isinstance(item, dict) or set(item) != {"inputs", "output"}:
                raise GaifiaError("malformed n-ary validation example")
            if not isinstance(item["inputs"], list):
                raise GaifiaError("n-ary validation inputs must be a list")
            budget.consume_steps()
            predicted = evaluate_nary(expression, tuple(item["inputs"]),
                                       max_abs_value=maximum, budget=budget)
            checked += 1
            if predicted != item["output"]:
                return Validation(False, {"checked": checked},
                                  "held-out n-ary validation failed")
        return Validation(True, {"checked": checked},
                          "held-out n-ary validation passed")

    def execute(self, payload: object, inputs: dict[str, Any],
                budget: ResourceBudget) -> int:
        from .g28_nary_induction import evaluate_nary
        if not isinstance(inputs, dict) or not isinstance(inputs.get("inputs"), list):
            raise GaifiaError("n-ary execution requires an inputs list")
        maximum = inputs.get("max_abs_value", 1_000_000)
        budget.consume_steps()
        return evaluate_nary(self.decode(payload), tuple(inputs["inputs"]),
                             max_abs_value=maximum, budget=budget)


class RelationalRuleAdapter:
    domain = "relational_horn"
    grammar_version = 1

    @staticmethod
    def _term(term) -> dict:
        return {"name": term.name, "kind": term.kind.value, "type_name": term.type_name}

    @classmethod
    def _atom(cls, atom: Atom) -> dict:
        return {"predicate": atom.predicate, "context": atom.context,
                "arguments": [cls._term(t) for t in atom.arguments]}

    @staticmethod
    def _decode_term(data: object):
        from .core import Term, TermKind
        if not isinstance(data, dict) or set(data) != {"name", "kind", "type_name"}:
            raise GaifiaError("malformed relational term")
        return Term(data["name"], TermKind(data["kind"]), data["type_name"])

    @classmethod
    def _decode_atom(cls, data: object) -> Atom:
        if not isinstance(data, dict) or set(data) != {"predicate", "context", "arguments"}:
            raise GaifiaError("malformed relational atom")
        if not isinstance(data["arguments"], list):
            raise GaifiaError("malformed relational arguments")
        return Atom(data["predicate"], tuple(cls._decode_term(t) for t in data["arguments"]),
                    data["context"])

    @classmethod
    def encode_rule(cls, rule: Rule) -> dict:
        return {"rule_id": rule.rule_id, "head": cls._atom(rule.head),
                "body": [cls._atom(a) for a in rule.body]}

    @classmethod
    def decode_rule(cls, payload: object) -> Rule:
        if not isinstance(payload, dict) or set(payload) != {"rule_id", "head", "body"}:
            raise GaifiaError("malformed relational rule payload")
        if not isinstance(payload["body"], list):
            raise GaifiaError("malformed relational rule body")
        return Rule(payload["rule_id"], cls._decode_atom(payload["head"]),
                    tuple(cls._decode_atom(a) for a in payload["body"]))

    def validate(self, payload: object, evidence: dict[str, Any],
                 budget: ResourceBudget) -> Validation:
        rule = self.decode_rule(payload)
        facts = evidence.get("validation_facts")
        positives = evidence.get("positive_examples")
        negatives = evidence.get("negative_examples")
        if not all(isinstance(v, list) for v in (facts, positives, negatives)):
            raise GaifiaError("relational validation evidence must be lists")
        facts = [self._decode_atom(a) for a in facts]
        positives = [self._decode_atom(a) for a in positives]
        negatives = [self._decode_atom(a) for a in negatives]
        if not positives:
            raise GaifiaError("at least one held-out positive is required")
        if set(positives) & set(negatives):
            raise GaifiaError("held-out labels contradict")
        if any(a.predicate == rule.head.predicate for a in facts):
            raise GaifiaError("target predicate leakage in validation facts")
        result = infer(facts, (rule,), budget)
        if not result.complete:
            return Validation(False, {}, result.stop_reason or "validation incomplete")
        derived = set(result.facts)
        missed = sum(a not in derived for a in positives)
        false_positive = sum(a in derived for a in negatives)
        passed = missed == 0 and false_positive == 0
        return Validation(passed, {
            "validation_fact_count": len(facts),
            "positive_count": len(positives), "negative_count": len(negatives),
            "missed_positive": missed, "covered_negative": false_positive,
        }, "held-out relational validation passed" if passed else
           "held-out relational validation failed")

    def execute(self, payload: object, inputs: dict[str, Any],
                budget: ResourceBudget) -> Any:
        rule = self.decode_rule(payload)
        facts = inputs.get("facts")
        if not isinstance(facts, list):
            raise GaifiaError("relational execution requires a facts list")
        ground = [self._decode_atom(a) for a in facts]
        result = infer(ground, (rule,), budget)
        if not result.complete:
            raise GaifiaError(result.stop_reason or "relational execution incomplete")
        return result


def _envelope(domain: str, grammar_version: int, payload: object,
              evidence: dict[str, Any], provenance: Provenance,
              validation: Validation) -> dict[str, Any]:
    return {
        "lifecycle_schema": 1, "domain": domain,
        "grammar_version": grammar_version, "program": payload,
        "evidence": evidence, "validation": {
            "passed": validation.passed, "details": validation.evidence,
            "reason": validation.reason,
        }, "lifecycle": "active",
    }


def promote_procedure(store: PersistentCognitiveStore, record_id: str,
                      adapter: ProcedureAdapter, payload: object,
                      evidence: dict[str, Any], provenance: Provenance,
                      budget: ResourceBudget | None = None) -> Validation:
    """Validate then atomically persist one domain-specific procedure."""
    if store.get(record_id) is not None:
        raise GaifiaError(f"record already exists: {record_id}")
    budget = budget or ResourceBudget()
    validation = adapter.validate(payload, evidence, budget)
    if not validation.passed:
        return validation
    store.add(CognitiveRecord(
        record_id=record_id, kind="procedure",
        payload=_envelope(adapter.domain, adapter.grammar_version, payload,
                          evidence, provenance, validation),
        provenance=provenance,
    ))
    return validation


def execute_procedure(store: PersistentCognitiveStore, record_id: str,
                      registry: ProcedureRegistry, inputs: dict[str, Any],
                      budget: ResourceBudget | None = None) -> Any:
    """Reloaded execution uses the registered adapter matching the stored domain."""
    record = store.get(record_id)
    if record is None or record.kind != "procedure" or record.status is not RecordStatus.ACTIVE:
        raise GaifiaError("procedure is missing or inactive")
    payload = record.payload
    if payload.get("lifecycle_schema") != 1 or payload.get("lifecycle") != "active":
        raise GaifiaError("unsupported procedure lifecycle envelope")
    if payload.get("validation", {}).get("passed") is not True:
        raise GaifiaError("procedure has not passed validation")
    adapter = registry.get(payload.get("domain"))
    if payload.get("grammar_version") != adapter.grammar_version:
        raise GaifiaError("unsupported procedure grammar version")
    return adapter.execute(payload.get("program"), inputs, budget or ResourceBudget())


__all__ = [
    "ArithmeticExpressionAdapter", "NaryExpressionAdapter", "ProcedureRegistry", "RelationalRuleAdapter", "Validation",
    "execute_procedure", "promote_procedure",
]
