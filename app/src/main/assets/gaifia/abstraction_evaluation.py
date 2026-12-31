"""G10: measure whether reusable relational abstractions reduce inference work."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .core import Atom, ResourceBudget
from .reasoning import Rule, infer
from .representation_invention import invent_shared_intermediate_relation


@dataclass(frozen=True, slots=True)
class AbstractionEfficiencyResult:
    complete: bool
    equivalent: bool
    baseline_steps: int
    factored_steps: int
    baseline_derived: int
    factored_derived: int
    shared_prefix_length: int
    rewritten_rule_count: int
    stop_reason: str | None = None

    @property
    def steps_saved(self) -> int:
        return self.baseline_steps - self.factored_steps

    @property
    def savings_fraction(self) -> float:
        if self.baseline_steps == 0:
            return 0.0
        return self.steps_saved / self.baseline_steps


def evaluate_abstraction_efficiency(
    facts: Iterable[Atom],
    rules: Iterable[Rule],
    *,
    max_steps: int = 2_000_000,
    max_candidates: int = 200_000,
    max_wall_seconds: float = 20.0,
) -> AbstractionEfficiencyResult:
    """Compare exact closure and deterministic join-attempt counts.

    The baseline runs the original procedures. The factored version runs the
    G9 definition plus rewritten procedures. Both receive identical facts and
    independent equal budgets. A result is complete only if both closures and
    the abstraction search complete. This measures evaluator work, not wall
    clock performance, memory, or universal benefits of abstraction.
    """
    original_facts = tuple(facts)
    original_rules = tuple(rules)
    invention_budget = ResourceBudget(
        max_steps=max_steps, max_candidates=max_candidates,
        max_wall_seconds=max_wall_seconds,
    )
    invention = invent_shared_intermediate_relation(
        original_rules, budget=invention_budget
    )
    if not invention.complete or not invention.invented:
        return AbstractionEfficiencyResult(
            False, False, 0, 0, 0, 0, 0, 0,
            invention.stop_reason or "no eligible shared abstraction",
        )

    baseline_budget = ResourceBudget(
        max_steps=max_steps, max_candidates=max_candidates,
        max_wall_seconds=max_wall_seconds,
    )
    factored_budget = ResourceBudget(
        max_steps=max_steps, max_candidates=max_candidates,
        max_wall_seconds=max_wall_seconds,
    )
    baseline = infer(original_facts, original_rules, baseline_budget)
    factored_rules = (invention.definition_rule, *invention.rewritten_rules)
    factored = infer(original_facts, factored_rules, factored_budget)
    complete = baseline.complete and factored.complete
    # The factored closure intentionally contains additional intermediate
    # atoms. Compare the original vocabulary's projection, not raw set equality.
    original_predicates = {atom.predicate for atom in original_facts}
    original_predicates.update(rule.head.predicate for rule in original_rules)
    projected_factored = frozenset(
        atom for atom in factored.facts if atom.predicate in original_predicates
    )
    equivalent = complete and baseline.facts == projected_factored
    return AbstractionEfficiencyResult(
        complete, equivalent, baseline_budget.steps_used,
        factored_budget.steps_used, len(baseline.facts), len(projected_factored),
        invention.shared_prefix_length, len(invention.rewritten_rules),
        None if complete else (baseline.stop_reason or factored.stop_reason),
    )


__all__ = ["AbstractionEfficiencyResult", "evaluate_abstraction_efficiency"]
