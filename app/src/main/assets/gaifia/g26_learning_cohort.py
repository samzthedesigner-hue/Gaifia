"""G26: bounded multi-episode cohort runner over the shared G24 lifecycle.

Each episode receives its own disjoint train/validation evidence and procedure
identity, while all promoted procedures share one persistent cognitive store.
This tests repeated acquisition and restart durability, not cross-domain
understanding or unrestricted program learning.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .core import GaifiaError, Provenance, ResourceBudget
from .persistent_store import PersistentCognitiveStore
from .arithmetic_induction import ArithmeticExample
from .g24_learning_cycle import LearningCycleResult, run_arithmetic_learning_cycle


@dataclass(frozen=True, slots=True)
class LearningEpisode:
    episode_id: str
    procedure_id: str
    training: tuple[ArithmeticExample, ...]
    validation: tuple[ArithmeticExample, ...]
    provenance: Provenance
    max_operators: int = 2
    constants: tuple[int, ...] = (-1, 0, 1, 2)


@dataclass(frozen=True, slots=True)
class CohortResult:
    episodes: tuple[LearningCycleResult, ...]
    learned: tuple[str, ...]
    not_learned: tuple[str, ...]
    deferred: tuple[str, ...]
    invalid: tuple[str, ...]

    @property
    def complete(self) -> bool:
        return not self.deferred and not self.invalid


def run_learning_cohort(
    store: PersistentCognitiveStore,
    episodes: Iterable[LearningEpisode],
    *,
    budget_per_episode: ResourceBudget | None = None,
) -> CohortResult:
    """Run independent bounded episodes against one durable store.

    A malformed episode is isolated and reported; it cannot prevent later
    episodes from running. Each episode uses a fresh budget unless a caller
    deliberately supplies one (which is still consumed cumulatively).
    """
    rows = tuple(episodes)
    if not rows:
        raise GaifiaError("at least one learning episode is required")
    ids = [row.episode_id for row in rows]
    procedures = [row.procedure_id for row in rows]
    if any(not value.strip() for value in ids + procedures):
        raise GaifiaError("episode and procedure IDs must be non-empty")
    if len(set(ids)) != len(ids) or len(set(procedures)) != len(procedures):
        raise GaifiaError("episode and procedure IDs must be unique")

    results: list[LearningCycleResult] = []
    invalid: list[str] = []
    for row in rows:
        try:
            result = run_arithmetic_learning_cycle(
                store, row.procedure_id, row.training, row.validation,
                row.provenance, max_operators=row.max_operators,
                constants=row.constants, budget=budget_per_episode,
            )
            results.append(result)
        except GaifiaError as exc:
            invalid.append(f"{row.episode_id}:{exc}")

    learned = tuple(x.procedure_id for x in results
                    if x.status == "learned" and x.procedure_id is not None)
    deferred = tuple(x.experience_id for x in results if x.status == "deferred")
    not_learned = tuple(x.experience_id for x in results
                        if x.status not in {"learned", "deferred"})
    return CohortResult(tuple(results), learned, not_learned, deferred,
                        tuple(invalid))


__all__ = ["CohortResult", "LearningEpisode", "run_learning_cohort"]
