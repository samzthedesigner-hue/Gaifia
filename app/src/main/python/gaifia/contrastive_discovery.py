"""G12: contrastive evaluation of observation-first relational abstractions.

G11 support nominates recurring motifs. G12 evaluates their predictive
usefulness against explicit positive and negative endpoint-pair evidence.
Candidates remain proposals; this module never promotes them to trusted state.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .core import Atom, BudgetExceeded, ResourceBudget
from .motif_discovery import MotifProposal, discover_recurrent_motifs
from .reasoning import infer


@dataclass(frozen=True, slots=True, order=True)
class ContrastivePair:
    context: str
    left: str
    right: str

    def __post_init__(self) -> None:
        if not self.context.strip() or not self.left.strip() or not self.right.strip():
            raise ValueError("contrastive pairs require context and two endpoints")
        if self.left == self.right:
            raise ValueError("contrastive pair endpoints must differ")


@dataclass(frozen=True, slots=True)
class MotifScore:
    proposal: MotifProposal
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float
    eligible: bool


@dataclass(frozen=True, slots=True)
class ContrastiveDiscoveryResult:
    scores: tuple[MotifScore, ...]
    selected: MotifScore | None
    complete: bool
    motifs_examined: int
    stop_reason: str | None = None


def evaluate_contrastive_motifs(
    observations: Iterable[Atom],
    positive_pairs: Iterable[ContrastivePair],
    negative_pairs: Iterable[ContrastivePair],
    *,
    min_support: int = 2,
    min_precision: float = 1.0,
    min_recall: float = 0.0,
    max_proposals: int = 100,
    budget: ResourceBudget | None = None,
) -> ContrastiveDiscoveryResult:
    """Discover motifs, score their predictions against contrastive labels.

    A motif is eligible only when it meets both thresholds and has at least
    one true positive. The selected proposal maximizes F1, then precision,
    then recall, then support, with a deterministic predicate-name tie-break.
    Both discovery and inference consume the same caller-supplied budget.
    """
    if not 0.0 <= min_precision <= 1.0 or not 0.0 <= min_recall <= 1.0:
        raise ValueError("precision and recall thresholds must be in [0, 1]")
    budget = budget or ResourceBudget()
    facts = tuple(observations)
    positives = frozenset(positive_pairs)
    negatives = frozenset(negative_pairs)
    if positives & negatives:
        raise ValueError("a pair cannot be both positive and negative")
    discovery = discover_recurrent_motifs(
        facts, min_support=min_support, max_proposals=max_proposals, budget=budget
    )
    if not discovery.complete:
        return ContrastiveDiscoveryResult((), None, False, 0, discovery.stop_reason)

    scores: list[MotifScore] = []
    try:
        for proposal in discovery.proposals:
            budget.consume_candidate()
            result = infer(facts, (proposal.definition,), budget)
            if not result.complete:
                return ContrastiveDiscoveryResult(
                    (), None, False, len(scores), result.stop_reason
                )
            head = proposal.definition.head
            predicted = {
                ContrastivePair(head.context, atom.arguments[0].name, atom.arguments[1].name)
                for atom in result.facts
                if atom.predicate == head.predicate and len(atom.arguments) == 2
            }
            tp = len(predicted & positives)
            fp = len(predicted & negatives)
            fn = len(positives - predicted)
            precision = tp / (tp + fp) if tp + fp else 0.0
            recall = tp / (tp + fn) if tp + fn else 0.0
            f1 = (2 * precision * recall / (precision + recall)
                  if precision + recall else 0.0)
            eligible = tp > 0 and precision >= min_precision and recall >= min_recall
            scores.append(MotifScore(
                proposal, tp, fp, fn, precision, recall, f1, eligible
            ))
    except BudgetExceeded as exc:
        return ContrastiveDiscoveryResult((), None, False, len(scores), str(exc))

    scores.sort(key=lambda s: (
        -s.f1, -s.precision, -s.recall, -s.proposal.support,
        s.proposal.definition.head.predicate,
    ))
    eligible_scores = [score for score in scores if score.eligible]
    selected = eligible_scores[0] if eligible_scores else None
    return ContrastiveDiscoveryResult(
        tuple(scores), selected, True, len(scores), None
    )


__all__ = [
    "ContrastiveDiscoveryResult", "ContrastivePair", "MotifScore",
    "evaluate_contrastive_motifs",
]
