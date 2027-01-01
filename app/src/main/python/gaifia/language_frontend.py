"""Controlled compositional language slice for Gaifia's F2 foundation.

This is deliberately a small, inspectable grammar—not a general-English parser.
It composes open-class noun phrases with explicit constructions, preserves
negation and conditional scope, and abstains on unsupported syntax. Parsed
meaning is a candidate interpretation; it never grants execution permission.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re

from .core import GaifiaError
from .g34_intent_frame import (
    EvidenceSpan, IntentCandidate, IntentResolution, PermissionScope,
    ResolutionStatus, SpeechAct, TaskFamily, resolve_intent,
)


_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_'-]*|[0-9]+|[?.!,;:]")
_RESERVED = {
    "is", "are", "was", "were", "be", "not", "no", "if", "then",
    "what", "who", "where", "when", "why", "how", "do", "does",
    "did", "the", "a", "an", "and", "or", "but", "to",
}
_RELATIONS = {"is", "are", "were", "contains", "has", "cause", "causes", "supports", "needs"}
_ACTIONS = {
    "explain": TaskFamily.EXPLAIN,
    "describe": TaskFamily.EXPLAIN,
    "define": TaskFamily.EXPLAIN,
    "why": TaskFamily.EXPLAIN,
    "compare": TaskFamily.EXPLAIN,
    "calculate": TaskFamily.COMPUTE,
    "classify": TaskFamily.EXPLAIN,
}


class ParseStatus(str, Enum):
    PARSED = "parsed"
    ABSTAINED = "abstained"


@dataclass(frozen=True, slots=True)
class Token:
    text: str
    normalized: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class Meaning:
    construction: str
    speech_act: SpeechAct
    task_family: TaskFamily
    subject: str | None = None
    relation: str | None = None
    object: str | None = None
    polarity: bool = True
    question_kind: str | None = None
    condition: "Meaning | None" = None
    consequence: "Meaning | None" = None
    action: str | None = None
    target: str | None = None
    source_span: EvidenceSpan | None = None


@dataclass(frozen=True, slots=True)
class LanguageParse:
    status: ParseStatus
    source_text: str
    tokens: tuple[Token, ...]
    meaning: Meaning | None
    intent: IntentResolution
    reason: str


def tokenize(text: str) -> tuple[Token, ...]:
    """Tokenize with exact character offsets; punctuation is retained."""
    if not isinstance(text, str):
        raise GaifiaError("language input must be text")
    return tuple(Token(m.group(0), m.group(0).casefold(), m.start(), m.end())
                 for m in _TOKEN.finditer(text))


def _content(tokens: tuple[Token, ...]) -> tuple[Token, ...]:
    return tuple(t for t in tokens if t.normalized not in {".", "?", "!", ",", ";", ":"})


def _span(tokens: tuple[Token, ...]) -> EvidenceSpan:
    return EvidenceSpan(tokens[0].start, tokens[-1].end)


def _phrase(tokens: tuple[Token, ...]) -> str:
    return " ".join(t.text for t in tokens).strip()


def _split_once(tokens: tuple[Token, ...], marker: str):
    for i, token in enumerate(tokens):
        if token.normalized == marker:
            return tokens[:i], tokens[i + 1:]
    return None


def _proposition(tokens: tuple[Token, ...], source_span: EvidenceSpan) -> Meaning | None:
    """Parse a simple copular or explicitly listed relational proposition."""
    if len(tokens) < 3:
        return None
    relation_index = next((i for i, t in enumerate(tokens)
                           if t.normalized in _RELATIONS and i > 0), None)
    if relation_index is None or relation_index == len(tokens) - 1:
        return None
    subject_tokens = tokens[:relation_index]
    rest = tokens[relation_index + 1:]
    polarity = True
    if rest and rest[0].normalized in {"not", "no"}:
        polarity, rest = False, rest[1:]
    if not subject_tokens or not rest:
        return None
    relation = tokens[relation_index].normalized
    if relation == "cause":
        relation = "causes"
    elif relation == "were":
        relation = "is"
    return Meaning("relational-proposition", SpeechAct.STATEMENT,
                   TaskFamily.LEARN, _phrase(subject_tokens), relation,
                   _phrase(rest), polarity, source_span=source_span)


def _make_intent(text: str, meaning: Meaning) -> IntentResolution:
    span = meaning.source_span or EvidenceSpan(0, len(text))
    if meaning.speech_act is SpeechAct.STATEMENT:
        outcome = "interpret and learn the stated proposition"
    elif meaning.question_kind == "wh":
        outcome = "explain " + (meaning.target or "the requested subject")
    elif meaning.question_kind == "yes_no":
        outcome = "evaluate the proposition and explain the answer"
    else:
        outcome = (meaning.action or "explain") + " " + (meaning.target or "the subject")
    candidate = IntentCandidate(
        candidate_id="controlled-language-1",
        speech_act=meaning.speech_act,
        task_family=meaning.task_family,
        desired_outcome=outcome,
        constraints=("controlled-grammar interpretation",),
        evidence=(span,),
        confidence=0.90,
        confidence_basis="exact match to a documented compositional construction",
        permission=PermissionScope.NONE,
    )
    return resolve_intent(text, (candidate,), minimum_confidence=0.70)


def parse_controlled_utterance(text: str) -> LanguageParse:
    """Parse the measured F2 grammar and abstain on unsupported constructions.

    Supported constructions:
      * subject + copula/relation + object, with scoped 'not';
      * 'what is <subject>?' and 'why <proposition>?';
      * 'is <subject> [not] <object>?' yes/no questions;
      * explicit imperative verbs such as 'explain <topic>';
      * 'if <proposition>, then <proposition>' conditionals;
      * 'what if <variable> were [not] present/absent?' counterfactual
        interventions over an explicitly supplied structural model.

    Open-class content words are allowed inside noun phrases. This does not
    establish lexical semantics beyond their role in the parsed construction.
    """
    if not isinstance(text, str) or not text.strip():
        empty = resolve_intent(text if isinstance(text, str) else "", ())
        return LanguageParse(ParseStatus.ABSTAINED, text if isinstance(text, str) else "",
                             (), None, empty, "input is empty or not text")
    all_tokens = tokenize(text)
    tokens = _content(all_tokens)
    if not tokens:
        empty = resolve_intent(text, ())
        return LanguageParse(ParseStatus.ABSTAINED, text, all_tokens, None, empty,
                             "no lexical tokens were found")

    # Quotation marks and embedded punctuation are not silently discarded:
    # unsupported discourse boundaries must not change command scope.
    if any(ch in text for ch in ('"', "“", "”", "'")):
        empty = resolve_intent(text, ())
        return LanguageParse(ParseStatus.ABSTAINED, text, all_tokens, None, empty,
                             "quoted or apostrophized input is outside this grammar")

    # Conditional construction: parse both clauses independently; 'then' is
    # structural and cannot leak negation or arguments across the boundary.
    if tokens[0].normalized == "if":
        split = _split_once(tokens[1:], "then")
        if split is not None:
            left, right = split
            left = tuple(t for t in left if t.normalized != ",")
            right = tuple(t for t in right if t.normalized != ",")
            if left and right:
                cond = _proposition(left, _span(left))
                consequence = _proposition(right, _span(right))
                if cond and consequence:
                    meaning = Meaning("conditional", SpeechAct.STATEMENT,
                                      TaskFamily.LEARN, condition=cond,
                                      consequence=consequence,
                                      source_span=_span(tokens))
                    return LanguageParse(ParseStatus.PARSED, text, all_tokens,
                                         meaning, _make_intent(text, meaning),
                                         "conditional parsed compositionally")
        return _abstain(text, all_tokens, "conditional does not match the supported clause grammar")

    # Wh-question construction.
    if tokens[0].normalized == "what" and len(tokens) >= 3 and tokens[1].normalized == "is":
        target = _phrase(tokens[2:])
        meaning = Meaning("wh-question", SpeechAct.QUESTION, TaskFamily.EXPLAIN,
                          question_kind="wh", target=target,
                          source_span=_span(tokens))
        return LanguageParse(ParseStatus.PARSED, text, all_tokens, meaning,
                             _make_intent(text, meaning), "wh-question parsed")

    # Counterfactual construction: explicit variable state is a hypothetical
    # intervention, not an observed fact or a causal conclusion.
    if (len(tokens) >= 4 and tokens[0].normalized == "what"
            and tokens[1].normalized == "if"):
        clause = tuple(tokens[2:])
        proposition = _proposition(clause, _span(clause))
        if proposition is not None and proposition.relation == "is":
            stated = proposition.object.casefold()
            state = None
            if stated in {"absent", "missing", "not present", "present"}:
                state = stated == "present"
            elif stated in {"true", "false", "on", "off", "active", "inactive"}:
                state = stated in {"true", "on", "active"}
            if not proposition.polarity and state is not None:
                state = not state
            if state is not None:
                canonical = Meaning(
                    proposition.construction, proposition.speech_act,
                    proposition.task_family, proposition.subject, "is",
                    "present" if state else "absent", True,
                    source_span=proposition.source_span,
                )
                meaning = Meaning(
                    "counterfactual-question", SpeechAct.QUESTION, TaskFamily.EXPLAIN,
                    question_kind="counterfactual", target=proposition.subject,
                    condition=canonical, source_span=_span(tokens),
                )
                return LanguageParse(
                    ParseStatus.PARSED, text, all_tokens, meaning,
                    _make_intent(text, meaning),
                    "counterfactual intervention parsed; no factual or causal claim inferred",
                )
        return _abstain(text, all_tokens,
                        "counterfactual requires an explicit supported variable state")

    if tokens[0].normalized == "why":
        clause = tuple(tokens[1:])
        if clause and clause[0].normalized in {"do", "does", "did"}:
            clause = clause[1:]
        proposition = _proposition(clause, _span(clause)) if clause else None
        if proposition:
            meaning = Meaning("why-question", SpeechAct.QUESTION,
                              TaskFamily.EXPLAIN, question_kind="why",
                              target=_phrase(clause), condition=proposition,
                              source_span=_span(tokens))
            return LanguageParse(ParseStatus.PARSED, text, all_tokens, meaning,
                                 _make_intent(text, meaning), "why-question parsed")
        return _abstain(text, all_tokens, "why-question requires a supported proposition")

    # Yes/no question with copula inversion.
    if tokens[0].normalized in {"is", "are"} and len(tokens) >= 3:
        subject = tokens[1:]
        polarity = True
        if len(subject) >= 2 and subject[1].normalized == "not":
            subject = (subject[0],) + subject[2:]
            polarity = False
        if len(subject) >= 2:
            # First remaining content phrase is subject; the last token is
            # predicate. This intentionally bounded pattern is explicit.
            meaning = Meaning("yes-no-question", SpeechAct.QUESTION,
                              TaskFamily.EXPLAIN, _phrase(subject[:-1]),
                              tokens[0].normalized, subject[-1].text, polarity,
                              question_kind="yes_no", source_span=_span(tokens))
            return LanguageParse(ParseStatus.PARSED, text, all_tokens, meaning,
                                 _make_intent(text, meaning), "yes/no question parsed")

    # Imperatives are recognized only at sentence start and only from an
    # explicit action lexicon. Quoted text never reaches this branch.
    if (tokens[0].normalized in _ACTIONS and len(tokens) > 1
            and not any(t.normalized in {"and", "or", "but"} for t in tokens[1:])):
        action = tokens[0].normalized
        target = _phrase(tokens[1:])
        meaning = Meaning("imperative", SpeechAct.REQUEST, _ACTIONS[action],
                          action=action, target=target, source_span=_span(tokens))
        return LanguageParse(ParseStatus.PARSED, text, all_tokens, meaning,
                             _make_intent(text, meaning), "imperative parsed")

    proposition = _proposition(tokens, _span(tokens))
    if proposition:
        return LanguageParse(ParseStatus.PARSED, text, all_tokens, proposition,
                             _make_intent(text, proposition),
                             "relational proposition parsed")
    return _abstain(text, all_tokens, "utterance is outside the measured controlled grammar")


def _abstain(text: str, tokens: tuple[Token, ...], reason: str) -> LanguageParse:
    intent = resolve_intent(text, ())
    return LanguageParse(ParseStatus.ABSTAINED, text, tokens, None, intent, reason)


__all__ = ["LanguageParse", "Meaning", "ParseStatus", "Token",
           "parse_controlled_utterance", "tokenize"]
