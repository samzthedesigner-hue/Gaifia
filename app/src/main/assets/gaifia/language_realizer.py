"""Deterministic realization of verified cognitive outcomes.

This is a bounded renderer, not a language model. It verbalizes only typed
answers, derived facts, clarification requests and explicit abstentions.
"""
from __future__ import annotations


def _clean(value, limit=1000):
    text = str(value).strip()
    return text[:limit]


def _render_fact(atom):
    args = ", ".join(_clean(term.name, 100) for term in atom.arguments)
    return f"{_clean(atom.predicate, 100)}({args})"


def realize_runtime_result(result, *, max_chars=4000):
    """Render a RuntimeResult without inventing facts or filling missing values."""
    status = getattr(result, "status", "abstained")
    if status == "needs_information":
        inquiry = getattr(result, "inquiry", None)
        questions = tuple(getattr(inquiry, "questions", ())) if inquiry else ()
        texts = [_clean(getattr(question, "text", question), 500) for question in questions]
        if texts:
            return ("I need more verified information before continuing: "
                    + "; ".join(texts))[:max_chars]
        return "I need more verified information before continuing."

    if status in {"deferred_resources", "deferred"}:
        return ("This task is deferred because the required resources are not "
                "currently available within the activation budget: "
                + _clean(getattr(result, "reason", "resource limit"), 1000))[:max_chars]

    if status in {"abstained", "rejected", "cancelled"}:
        return ("I cannot safely complete this task: "
                + _clean(getattr(result, "reason", "the request was not understood"), 1000))[:max_chars]

    control = getattr(result, "control", None)
    execution = getattr(control, "execution", None) if control is not None else None
    outputs = getattr(execution, "outputs", {}) if execution is not None else {}
    if not outputs and control is not None:
        replay = getattr(control, "replay_payload", None)
        if isinstance(replay, dict):
            outputs = replay.get("replay_outputs", {})
    for value in outputs.values():
        kind = getattr(value, "kind", None)
        data = getattr(value, "data", None)
        if kind == "answer" and isinstance(data, dict):
            topic = _clean(data.get("topic", "Answer"), 200)
            text = _clean(data.get("text", ""), 3000)
            if text:
                return f"{topic}: {text}"[:max_chars]
        if kind == "inference_summary":
            facts = tuple(getattr(data, "facts", ()))
            if facts:
                rendered = "; ".join(_render_fact(atom) for atom in facts[:12])
                suffix = "" if getattr(data, "complete", False) else " (inference incomplete)"
                return ("Derived facts: " + rendered + suffix)[:max_chars]
            return "The inference operation completed but derived no new facts."

    if status == "executed":
        return "The cognitive task completed; no displayable answer was produced."
    return _clean(getattr(result, "reason", status), max_chars)


__all__ = ["realize_runtime_result"]
