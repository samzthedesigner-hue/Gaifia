"""G84: executable GSM8K arithmetic experience-to-learner bridge.

This is a deliberately narrow real learner path. It uses G14's bounded
expression induction and evaluates on source-family-disjoint validation and
test groups. It does not claim general mathematical or natural-language ability.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Any, Iterable

from .arithmetic_induction import ArithmeticExample, Expr, evaluate, induce_arithmetic_procedures, render
from .core import GaifiaError, ResourceBudget


@dataclass(frozen=True, slots=True)
class ArithmeticCurriculumReport:
    dataset_id: str
    revision: str
    curriculum_digest: str
    training_groups: tuple[str, ...]
    validation_groups: tuple[str, ...]
    test_groups: tuple[str, ...]
    training_examples: int
    validation_examples: int
    test_examples: int
    selected_procedure: str | None
    ambiguous: bool
    training_accuracy: float
    validation_accuracy: float
    test_accuracy: float
    passed: bool
    reasons: tuple[str, ...]


def _bucket(group_id: str) -> int:
    return int(hashlib.sha256(group_id.encode("utf-8")).hexdigest()[:8], 16) % 10


def _extract(row: dict[str, Any]) -> tuple[str, str, ArithmeticExample]:
    group = row.get("group_id")
    payload = row.get("content")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except (ValueError, RecursionError) as exc:
            raise GaifiaError("typed arithmetic experience content is not valid JSON") from exc
    if not isinstance(group, str) or not group.strip() or not isinstance(payload, dict):
        raise GaifiaError("typed arithmetic experience requires group_id and object content")
    if payload.get("task_type") != "arithmetic":
        raise GaifiaError("G14 arithmetic learner cannot consume this task type")
    values = (payload.get("x"), payload.get("y"), payload.get("output"))
    if any(not isinstance(v, int) or isinstance(v, bool) for v in values):
        raise GaifiaError("arithmetic learner requires integer x, y and output")
    return str(row.get("experience_id") or ""), group, ArithmeticExample(*values)


def train_gsm8k_arithmetic(
    rows: Iterable[dict[str, Any]], *, dataset_id: str, revision: str,
    max_records: int = 500, budget: ResourceBudget | None = None,
) -> ArithmeticCurriculumReport:
    """Train G14 from approved typed rows; no free-text parsing occurs here."""
    if not dataset_id or not revision:
        raise GaifiaError("dataset identity and immutable revision are required")
    if isinstance(max_records, bool) or not 3 <= max_records <= 5000:
        raise GaifiaError("max_records must be in 3..5000")
    accepted = []
    seen_ids = set()
    rejected = []
    for index, row in enumerate(rows):
        if index >= max_records:
            break
        if not isinstance(row, dict):
            rejected.append(f"{index}:not_object")
            continue
        try:
            eid, group, example = _extract(row)
            if not eid or eid in seen_ids:
                raise GaifiaError("missing or duplicate experience_id")
            seen_ids.add(eid)
            accepted.append((eid, group, example))
        except GaifiaError as exc:
            rejected.append(f"{index}:{exc}")
    groups = sorted({group for _, group, _ in accepted})
    if len(groups) < 5:
        raise GaifiaError("at least five independent source-family groups are required for train/validation/test")
    # Stable hash buckets are deterministic and do not inspect answers.
    validation_groups = tuple(g for g in groups if _bucket(g) in (0, 1))
    test_groups = tuple(g for g in groups if _bucket(g) in (2, 3))
    training_groups = tuple(g for g in groups if g not in set(validation_groups) | set(test_groups))
    # Small datasets can hash into empty partitions; deterministic rank fallback.
    if not validation_groups or not test_groups or not training_groups:
        ranked = sorted(groups, key=lambda g: hashlib.sha256(g.encode()).hexdigest())
        validation_groups, test_groups = (ranked[0],), (ranked[1],)
        training_groups = tuple(ranked[2:])
    train_set, valid_set, test_set = set(training_groups), set(validation_groups), set(test_groups)
    partitions = {
        "train": [e for e in accepted if e[1] in train_set],
        "validation": [e for e in accepted if e[1] in valid_set],
        "test": [e for e in accepted if e[1] in test_set],
    }
    if any(not partitions[name] for name in partitions):
        raise GaifiaError("source-family split produced an empty partition")
    train_examples = tuple(e[2] for e in partitions["train"])
    if len({(e.x, e.y) for e in train_examples}) != len(train_examples):
        raise GaifiaError("duplicate arithmetic input pairs in training partition")
    active_budget = budget or ResourceBudget(
        max_steps=100_000, max_candidates=2_000, max_records=max_records,
        max_wall_seconds=20.0, max_depth=32,
    )
    result = induce_arithmetic_procedures(
        train_examples, max_operators=1, budget=active_budget,
    )
    if not result.complete:
        raise GaifiaError("G14 induction did not complete within its resource budget")
    if result.selected is None:
        reason = "ambiguous minimum-complexity procedure" if result.ambiguous else "no exact procedure found"
        raise GaifiaError(reason)
    def accuracy(name: str) -> float:
        examples = partitions[name]
        return sum(evaluate(result.selected, e[2].x, e[2].y) == e[2].output for e in examples) / len(examples)
    train_acc, valid_acc, test_acc = accuracy("train"), accuracy("validation"), accuracy("test")
    digest_payload = "\n".join(sorted(
        f"{eid}|{group}|{example.x}|{example.y}|{example.output}"
        for eid, group, example in accepted
    ))
    digest = hashlib.sha256(
        f"{dataset_id}|{revision}|{digest_payload}".encode("utf-8")
    ).hexdigest()
    if rejected:
        raise GaifiaError("typed curriculum input contains rejected rows: " + "; ".join(rejected[:8]))
    reasons = ()
    return ArithmeticCurriculumReport(
        dataset_id, revision, digest, training_groups, validation_groups, test_groups,
        len(partitions["train"]), len(partitions["validation"]), len(partitions["test"]),
        render(result.selected), result.ambiguous, train_acc, valid_acc, test_acc,
        valid_acc == 1.0 and test_acc == 1.0, reasons,
    )


__all__ = ["ArithmeticCurriculumReport", "train_gsm8k_arithmetic"]
