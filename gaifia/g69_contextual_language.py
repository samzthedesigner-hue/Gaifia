"""G69: bounded discourse context and explicit correction resolution.

This layer resolves a deliberately small set of anaphoric references against
recent parsed utterances. It never guesses between multiple antecedents and
never grants action permission; the resolved text is parsed again by the
existing controlled-language front end.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .core import GaifiaError
from .language_frontend import DEFAULT_LEXICON, LanguageLexicon, LanguageParse, ParseStatus, parse_controlled_utterance


class ContextStatus(str, Enum):
    RESOLVED = "resolved"
    CORRECTION = "correction"
    NEEDS_CLARIFICATION = "needs_clarification"
    ABSTAINED = "abstained"


@dataclass(frozen=True, slots=True)
class DiscourseTurn:
    original_text: str
    resolved_text: str
    parse: LanguageParse
    introduced_referents: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ContextResolution:
    status: ContextStatus
    resolved_text: str | None
    parse: LanguageParse | None
    antecedent: str | None
    reason: str


class BoundedDiscourseContext:
    """Small, explicit context window; no hidden model or unbounded transcript."""

    PRONOUNS = frozenset({"it", "this", "that", "they", "them"})
    MAX_TURNS = 12
    MAX_CHARS = 4096

    def __init__(self, *, max_turns: int = MAX_TURNS, lexicon: LanguageLexicon = DEFAULT_LEXICON):
        if isinstance(max_turns, bool) or not isinstance(max_turns, int) or not 1 <= max_turns <= self.MAX_TURNS:
            raise GaifiaError("context window must be in 1..12 turns")
        self.max_turns = max_turns
        self.lexicon = lexicon
        self._turns: list[DiscourseTurn] = []

    @property
    def turns(self) -> tuple[DiscourseTurn, ...]:
        return tuple(self._turns)

    def clear(self) -> None:
        self._turns.clear()

    @staticmethod
    def _referents(parsed: LanguageParse) -> tuple[str, ...]:
        meaning = parsed.meaning
        if meaning is None:
            return ()
        values = []
        for value in (meaning.subject, meaning.target):
            if isinstance(value, str) and value.strip():
                cleaned = value.strip()
                if cleaned.casefold() not in BoundedDiscourseContext.PRONOUNS and cleaned not in values:
                    values.append(cleaned)
        return tuple(values)

    def add(self, text: str) -> ContextResolution:
        if not isinstance(text, str) or not text.strip() or len(text) > self.MAX_CHARS:
            return ContextResolution(ContextStatus.ABSTAINED, None, None, None,
                                     "utterance is empty or exceeds the context character budget")

        stripped = text.strip()
        correction_prefixes = ("no,", "no ", "that is wrong,", "correction,")
        is_correction = stripped.casefold().startswith(correction_prefixes)
        candidate = stripped
        if is_correction:
            for prefix in correction_prefixes:
                if candidate.casefold().startswith(prefix):
                    candidate = candidate[len(prefix):].strip()
                    break

        parsed = parse_controlled_utterance(candidate, lexicon=self.lexicon)
        if parsed.status is not ParseStatus.PARSED or parsed.meaning is None:
            return ContextResolution(ContextStatus.ABSTAINED, None, parsed, None,
                                     "utterance is outside the supported controlled grammar")

        tokens = {token.normalized for token in parsed.tokens}
        used = tokens & self.PRONOUNS
        antecedent = None
        resolved_text = candidate
        if used:
            referents = []
            for turn in reversed(self._turns):
                for ref in turn.introduced_referents:
                    if ref.casefold() not in {item.casefold() for item in referents}:
                        referents.append(ref)
                if len(referents) > 1:
                    break
            if len(referents) != 1:
                return ContextResolution(ContextStatus.NEEDS_CLARIFICATION, None, parsed, None,
                                         "context reference has no unique recent antecedent")
            antecedent = referents[0]
            words = []
            for token in parsed.tokens:
                words.append(antecedent if token.normalized in used else token.text)
            # Preserve punctuation and spacing by replacing only token spans.
            pieces = []
            cursor = 0
            for token in parsed.tokens:
                pieces.append(candidate[cursor:token.start])
                pieces.append(antecedent if token.normalized in used else token.text)
                cursor = token.end
            pieces.append(candidate[cursor:])
            resolved_text = "".join(pieces)
            parsed = parse_controlled_utterance(resolved_text, lexicon=self.lexicon)
            if parsed.status is not ParseStatus.PARSED:
                return ContextResolution(ContextStatus.ABSTAINED, None, parsed, antecedent,
                                         "resolved utterance failed grammar validation")

        refs = self._referents(parsed)
        self._turns.append(DiscourseTurn(stripped, resolved_text, parsed, refs))
        if len(self._turns) > self.max_turns:
            del self._turns[:-self.max_turns]
        return ContextResolution(
            ContextStatus.CORRECTION if is_correction else ContextStatus.RESOLVED,
            resolved_text, parsed, antecedent,
            "explicit correction parsed against bounded context" if is_correction
            else "utterance parsed and added to bounded discourse context",
        )


__all__ = ["BoundedDiscourseContext", "ContextResolution", "ContextStatus", "DiscourseTurn"]
