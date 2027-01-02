"""Controlled compositional language slice for Gaifia's F2 foundation.

This is deliberately a small, inspectable grammar—not a general-English parser.
It composes open-class noun phrases with explicit constructions, preserves
negation and conditional scope, and abstains on unsupported syntax. Parsed
meaning is a candidate interpretation; it never grants execution permission.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable
import re

from .core import GaifiaError
from .g34_intent_frame import (
    EvidenceSpan, IntentCandidate, IntentResolution, PermissionScope,
    ResolutionStatus, SpeechAct, TaskFamily, resolve_intent,
)


_TOKEN = re.compile(r"[^\W\d_][\w'-]*|[0-9]+|[?.!,;:]", re.UNICODE)
_RESERVED = {
    "is", "are", "was", "were", "be", "not", "no", "if", "then",
    "what", "who", "where", "when", "why", "how", "do", "does",
    "did", "the", "a", "an", "and", "or", "but", "to",
}
_DEFAULT_RELATIONS = (
    (("is",), "is"), (("are",), "are"), (("was",), "is"), (("were",), "is"),
    (("be",), "is"), (("contains",), "contains"), (("contain",), "contains"),
    (("contained",), "contains"), (("has",), "has"), (("have",), "has"),
    (("had",), "has"), (("cause",), "causes"), (("causes",), "causes"),
    (("caused",), "causes"), (("supports",), "supports"), (("support",), "supports"),
    (("supported",), "supports"), (("needs",), "needs"), (("need",), "needs"),
    (("requires",), "requires"), (("require",), "requires"), (("uses",), "uses"),
    (("use",), "uses"), (("creates",), "creates"), (("create",), "creates"),
    (("produces",), "produces"), (("produce",), "produces"),
    (("increases",), "increases"), (("increase",), "increases"),
    (("decreases",), "decreases"), (("decrease",), "decreases"),
    (("prevents",), "prevents"), (("prevent",), "prevents"),
    (("enables",), "enables"), (("enable",), "enables"),
    (("changes",), "changes"), (("change",), "changes"),
    (("follows",), "follows"), (("follow",), "follows"),
    (("precedes",), "precedes"), (("precede",), "precedes"),
    (("belongs", "to"), "belongs_to"), (("consists", "of"), "consists_of"),
    (("depends", "on"), "depends_on"), (("part", "of"), "part_of"),
    (("located", "in"), "located_in"), (("occurs", "in"), "occurs_in"),
    (("happens", "in"), "occurs_in"), (("made", "of"), "made_of"),
    (("derived", "from"), "derived_from"), (("associated", "with"), "associated_with"),
    (("interacts", "with"), "interacts_with"), (("connected", "to"), "connected_to"),
    (("similar", "to"), "similar_to"), (("different", "from"), "different_from"),
)
_DEFAULT_ACTIONS = (
    ("explain", TaskFamily.EXPLAIN), ("describe", TaskFamily.EXPLAIN),
    ("define", TaskFamily.EXPLAIN), ("compare", TaskFamily.EXPLAIN),
    ("classify", TaskFamily.EXPLAIN), ("summarize", TaskFamily.EXPLAIN),
    ("analyse", TaskFamily.INVESTIGATE), ("analyze", TaskFamily.INVESTIGATE),
    ("investigate", TaskFamily.INVESTIGATE), ("calculate", TaskFamily.COMPUTE),
    ("compute", TaskFamily.COMPUTE), ("derive", TaskFamily.COMPUTE),
    ("prove", TaskFamily.INVESTIGATE), ("design", TaskFamily.CREATE),
    ("create", TaskFamily.CREATE), ("write", TaskFamily.CREATE),
    ("implement", TaskFamily.CREATE), ("debug", TaskFamily.TRANSFORM),
    ("repair", TaskFamily.TRANSFORM), ("review", TaskFamily.INVESTIGATE),
    ("translate", TaskFamily.TRANSFORM), ("rewrite", TaskFamily.TRANSFORM),
    ("extract", TaskFamily.RETRIEVE), ("identify", TaskFamily.RETRIEVE),
    ("find", TaskFamily.RETRIEVE), ("list", TaskFamily.RETRIEVE),
)


@dataclass(frozen=True, slots=True)
class LanguageLexicon:
    """Bounded, replaceable lexical/construction inventory for the frontend."""
    relation_patterns: tuple[tuple[tuple[str, ...], str], ...] = _DEFAULT_RELATIONS
    action_forms: tuple[tuple[str, TaskFamily], ...] = _DEFAULT_ACTIONS

    def __post_init__(self) -> None:
        if not 1 <= len(self.relation_patterns) <= 1000 or not 1 <= len(self.action_forms) <= 256:
            raise GaifiaError("language lexicon exceeds its bounded entry limits")
        patterns = [tuple(word.casefold() for word in pattern) for pattern, _ in self.relation_patterns]
        if len(set(patterns)) != len(patterns):
            raise GaifiaError("language lexicon contains duplicate relation patterns")
        for pattern, relation in self.relation_patterns:
            if (not 1 <= len(pattern) <= 4 or not relation.strip()
                    or any(not re.fullmatch(r"[^\W\d_][\w'-]*", word, re.UNICODE) for word in pattern)):
                raise GaifiaError("invalid relation construction in language lexicon")
        if len({form.casefold() for form, _ in self.action_forms}) != len(self.action_forms):
            raise GaifiaError("language lexicon contains duplicate action forms")
        if any(not isinstance(form, str) or not form.strip()
               or not isinstance(family, TaskFamily)
               for form, family in self.action_forms):
            raise GaifiaError("language action forms must be non-empty and typed")

    def with_relation_pattern(self, surface_pattern: tuple[str, ...],
                              canonical_relation: str) -> "LanguageLexicon":
        pattern = tuple(word.casefold().strip() for word in surface_pattern)
        if (not 1 <= len(pattern) <= 4 or not canonical_relation.strip()
                or any(not re.fullmatch(r"[^\W\d_][\w'-]*", word, re.UNICODE) for word in pattern)):
            raise GaifiaError("learned relation pattern is invalid")
        existing = dict((tuple(word.casefold() for word in words), relation)
                        for words, relation in self.relation_patterns)
        if pattern in existing:
            if existing[pattern] != canonical_relation:
                raise GaifiaError("conflicting relation labels for the same surface construction")
            return self
        return LanguageLexicon(
            relation_patterns=self.relation_patterns + ((pattern, canonical_relation),),
            action_forms=self.action_forms,
        )

    def with_action_form(self, surface_form: str, task_family: TaskFamily) -> "LanguageLexicon":
        """Add a human-labelled action word in any Unicode-script language."""
        tokens = tuple(token.normalized for token in tokenize(surface_form))
        if (len(tokens) != 1 or not tokens[0]
                or not isinstance(task_family, TaskFamily)
                or task_family is TaskFamily.UNKNOWN):
            raise GaifiaError("learned action form requires one word and a known task family")
        existing = dict((form.casefold(), family) for form, family in self.action_forms)
        if tokens[0] in existing:
            if existing[tokens[0]] is not task_family:
                raise GaifiaError("conflicting task-family labels for the same action form")
            return self
        if len(self.action_forms) >= 256:
            raise GaifiaError("language action inventory reached its 256-entry limit")
        return LanguageLexicon(
            relation_patterns=self.relation_patterns,
            action_forms=self.action_forms + ((tokens[0], task_family),),
        )

    def to_payload(self) -> dict[str, Any]:
        """Serialize the learned overlay for provenance-bound persistent memory."""
        defaults = set(_DEFAULT_RELATIONS)
        default_actions = set(_DEFAULT_ACTIONS)
        return {
            "schema": 2,
            "learned_patterns": [
                {"surface": list(surface), "relation": relation}
                for surface, relation in self.relation_patterns if (surface, relation) not in defaults
            ],
            "learned_actions": [
                {"surface": surface, "task_family": family.value}
                for surface, family in self.action_forms if (surface, family) not in default_actions
            ],
        }

    def with_relation_example(self, utterance: str, subject: str,
                              canonical_relation: str, object_phrase: str) -> "LanguageLexicon":
        """Induce a bounded subject–relation–object pattern from explicit labels."""
        tokens = tuple(t.normalized for t in _content(tokenize(utterance)))
        left = tuple(t.normalized for t in _content(tokenize(subject)))
        right = tuple(t.normalized for t in _content(tokenize(object_phrase)))
        if (not tokens or not left or not right or tokens[:len(left)] != left
                or tokens[-len(right):] != right or len(left) + len(right) >= len(tokens)):
            raise GaifiaError("annotated subject/object do not bound a clear relation phrase")
        middle = tokens[len(left):len(tokens) - len(right)]
        return self.with_relation_pattern(middle, canonical_relation)

    def learned_patterns(self) -> tuple[tuple[tuple[str, ...], str], ...]:
        defaults = set(_DEFAULT_RELATIONS)
        return tuple(row for row in self.relation_patterns if row not in defaults)


def load_language_lexicon(records: Iterable[Any]) -> LanguageLexicon:
    """Rebuild the active learned lexical overlay from provenance-bearing records."""
    lexicon = DEFAULT_LEXICON
    for record in records:
        if getattr(record, "kind", None) != "learned_language_lexicon":
            continue
        payload = getattr(record, "payload", None)
        if not isinstance(payload, dict) or payload.get("schema") not in (1, 2):
            continue
        patterns = payload.get("learned_patterns", [])
        actions = payload.get("learned_actions", []) if payload.get("schema") == 2 else []
        if (not isinstance(patterns, list) or len(patterns) > 1000
                or not isinstance(actions, list) or len(actions) > 256):
            continue
        candidate = lexicon
        try:
            for item in patterns:
                if (not isinstance(item, dict) or not isinstance(item.get("surface"), list)
                        or not isinstance(item.get("relation"), str)):
                    raise GaifiaError("stored language lexicon record has malformed entries")
                candidate = candidate.with_relation_pattern(tuple(item["surface"]), item["relation"])
            for item in actions:
                if not isinstance(item, dict) or not isinstance(item.get("surface"), str):
                    raise GaifiaError("stored language action record has malformed entries")
                candidate = candidate.with_action_form(
                    item["surface"], TaskFamily(item.get("task_family")),
                )
        except (GaifiaError, TypeError, AttributeError, ValueError):
            continue
        lexicon = candidate
    return lexicon


DEFAULT_LEXICON = LanguageLexicon()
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


@dataclass(frozen=True, slots=True)
class EnglishConstructionFeatures:
    """Evidence-only surface features; these are not a complete parse or truth claims."""
    determiners: tuple[str, ...] = ()
    pronouns: tuple[str, ...] = ()
    quantifiers: tuple[str, ...] = ()
    modal_auxiliaries: tuple[str, ...] = ()
    tense_markers: tuple[str, ...] = ()
    aspect_markers: tuple[str, ...] = ()
    voice_markers: tuple[str, ...] = ()
    coordination_markers: tuple[str, ...] = ()
    subordination_markers: tuple[str, ...] = ()
    prepositions: tuple[str, ...] = ()
    negation_markers: tuple[str, ...] = ()
    number_markers: tuple[str, ...] = ()
    contractions: tuple[str, ...] = ()


_DETERMINERS = frozenset({"a", "an", "the", "this", "that", "these", "those", "each", "every", "either", "neither"})
_PRONOUNS = frozenset({"i", "me", "my", "mine", "we", "us", "our", "ours", "you", "your", "yours", "he", "him", "his", "she", "her", "hers", "it", "its", "they", "them", "their", "theirs", "who", "whom", "whose", "which", "what", "someone", "anyone", "everyone", "nobody"})
_QUANTIFIERS = frozenset({"all", "both", "few", "fewer", "many", "much", "most", "more", "some", "several", "enough", "less", "least", "each", "every", "any", "no", "none"})
_MODALS = frozenset({"can", "could", "may", "might", "must", "shall", "should", "will", "would", "ought", "need"})
_PREPOSITIONS = frozenset({"aboard", "about", "above", "across", "after", "against", "along", "among", "around", "at", "before", "behind", "below", "beneath", "beside", "between", "beyond", "by", "despite", "down", "during", "for", "from", "in", "inside", "into", "near", "of", "off", "on", "onto", "out", "outside", "over", "past", "through", "throughout", "to", "toward", "under", "underneath", "until", "up", "upon", "with", "within", "without"})
_SUBORDINATORS = frozenset({"although", "because", "before", "if", "once", "since", "though", "unless", "until", "when", "whenever", "whereas", "wherever", "while", "after", "that", "which", "who", "whom", "whose"})
_NEGATORS = frozenset({"not", "no", "never", "neither", "nor", "nothing", "nobody", "nowhere", "hardly", "scarcely"})
_BE_FORMS = frozenset({"am", "is", "are", "was", "were", "be", "been", "being"})
_HAVE_FORMS = frozenset({"have", "has", "had", "having"})
_PAST_MARKERS = frozenset({"was", "were", "had", "did", "could", "would", "might"})
_PRESENT_MARKERS = frozenset({"am", "is", "are", "do", "does", "has", "have"})
_NUMBER_WORDS = frozenset({"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "hundred", "thousand", "million", "billion"})
_CONTRACTIONS = re.compile(r"(?i)\b(?:can't|cannot|couldn't|didn't|doesn't|don't|hadn't|hasn't|haven't|isn't|mustn't|needn't|shan't|shouldn't|wasn't|weren't|won't|wouldn't|i'm|you're|we're|they're|he's|she's|it's|that's|there's|here's|i've|we've|they've|you've|i'll|we'll|they'll|you'll)\\b")


def analyse_english_constructions(text: str) -> EnglishConstructionFeatures:
    """Extract bounded English surface-construction evidence without guessing syntax.

    This complements the conservative intent parser: a detected marker is only
    evidence that a form occurs in the input, not proof of its grammatical role.
    """
    if not isinstance(text, str):
        raise GaifiaError("English construction input must be text")
    tokens = tuple(t.normalized for t in tokenize(text))
    words = tuple(t for t in tokens if t not in {".", "?", "!", ",", ";", ":"})
    unique = lambda values: tuple(dict.fromkeys(t for t in words if t in values))
    modals = unique(_MODALS)
    tense = []
    if any(t in _PAST_MARKERS for t in words):
        tense.append("past_or_past_modal")
    if any(t in _PRESENT_MARKERS for t in words):
        tense.append("present_or_present_auxiliary")
    if any(t in {"will", "shall"} for t in words):
        tense.append("future_marked")
    aspects = []
    for index, word in enumerate(words[:-1]):
        following = words[index + 1]
        if word in _BE_FORMS and following.endswith("ing"):
            aspects.append("progressive_candidate")
        if word in _HAVE_FORMS and (following.endswith("ed") or following.endswith("en")):
            aspects.append("perfect_candidate")
    voice = []
    for index, word in enumerate(words[:-1]):
        if word in _BE_FORMS and (words[index + 1].endswith("ed") or words[index + 1].endswith("en")):
            voice.append("passive_candidate")
    numbers = tuple(t for t in words if t.isdigit() or t in _NUMBER_WORDS)
    contractions = tuple(match.group(0).casefold() for match in _CONTRACTIONS.finditer(text))
    return EnglishConstructionFeatures(
        determiners=unique(_DETERMINERS), pronouns=unique(_PRONOUNS),
        quantifiers=unique(_QUANTIFIERS), modal_auxiliaries=modals,
        tense_markers=tuple(tense), aspect_markers=tuple(dict.fromkeys(aspects)),
        voice_markers=tuple(dict.fromkeys(voice)),
        coordination_markers=unique(frozenset({"and", "or", "but", "nor", "yet"})),
        subordination_markers=unique(_SUBORDINATORS),
        prepositions=unique(_PREPOSITIONS), negation_markers=unique(_NEGATORS),
        number_markers=numbers, contractions=contractions,
    )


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


def _proposition(tokens: tuple[Token, ...], source_span: EvidenceSpan, lexicon: LanguageLexicon) -> Meaning | None:
    """Parse a simple copular or explicitly listed relational proposition."""
    if len(tokens) < 3:
        return None
    matches = []
    for index in range(1, len(tokens)):
        for pattern, canonical in lexicon.relation_patterns:
            width = len(pattern)
            if index + width < len(tokens) and tuple(
                    token.normalized for token in tokens[index:index + width]
            ) == tuple(word.casefold() for word in pattern):
                matches.append((width, index, canonical))
    if not matches:
        return None
    width, relation_index, relation = max(matches, key=lambda item: (item[0], -item[1]))
    subject_tokens = tokens[:relation_index]
    rest = tokens[relation_index + width:]
    polarity = True
    if rest and rest[0].normalized in {"not", "no"}:
        polarity, rest = False, rest[1:]
    if not subject_tokens or not rest:
        return None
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


def parse_controlled_utterance(text: str, *, lexicon: LanguageLexicon = DEFAULT_LEXICON) -> LanguageParse:
    """Parse the measured F2 grammar and abstain on unsupported constructions.

    Supported constructions:
      * subject + copula/relation + object, with scoped 'not';
      * 'what is <subject>?', 'why <proposition>?', and explicit 'what if <variable> is absent/present?' interventions;
      * 'is <subject> [not] <object>?' yes/no questions;
      * explicit imperative verbs such as 'explain <topic>';
      * 'if <proposition>, then <proposition>' conditionals;
      * 'what if <variable> were [not] present/absent?' counterfactual interventions.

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
                cond = _proposition(left, _span(left), lexicon)
                consequence = _proposition(right, _span(right), lexicon)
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
    if (tokens[0].normalized == "what" and len(tokens) > 2
            and tokens[1].normalized == "if"):
        clause = tuple(tokens[2:])
        proposition = _proposition(clause, _span(clause), lexicon) if clause else None
        if proposition is not None and proposition.relation in {"is", "are"}:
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
                    "counterfactual-question", SpeechAct.QUESTION,
                    TaskFamily.EXPLAIN, question_kind="counterfactual",
                    condition=canonical, target=proposition.subject,
                    source_span=_span(tokens),
                )
                return LanguageParse(ParseStatus.PARSED, text, all_tokens, meaning,
                                     _make_intent(text, meaning),
                                     "controlled counterfactual intervention parsed")
        return _abstain(text, all_tokens, "what-if question requires an explicit variable state")

    if tokens[0].normalized == "what" and len(tokens) >= 3 and tokens[1].normalized == "is":
        target = _phrase(tokens[2:])
        meaning = Meaning("wh-question", SpeechAct.QUESTION, TaskFamily.EXPLAIN,
                          question_kind="wh", target=target,
                          source_span=_span(tokens))
        return LanguageParse(ParseStatus.PARSED, text, all_tokens, meaning,
                             _make_intent(text, meaning), "wh-question parsed")

    if tokens[0].normalized == "why":
        clause = tuple(tokens[1:])
        if clause and clause[0].normalized in {"do", "does", "did"}:
            clause = clause[1:]
        proposition = _proposition(clause, _span(clause), lexicon) if clause else None
        if proposition:
            meaning = Meaning("why-question", SpeechAct.QUESTION,
                              TaskFamily.EXPLAIN, question_kind="why",
                              target=_phrase(clause), condition=proposition,
                              source_span=_span(tokens))
            return LanguageParse(ParseStatus.PARSED, text, all_tokens, meaning,
                                 _make_intent(text, meaning), "why-question parsed")
        return _abstain(text, all_tokens, "why-question requires a supported proposition")

    # Yes/no questions with lexical verbs (do/does/did) and multiword
    # predicates are composed through the same relation inventory.
    if tokens[0].normalized in {"do", "does", "did", "has", "have", "had"} and len(tokens) >= 4:
        clause = tuple(tokens[1:])
        proposition = _proposition(clause, _span(clause), lexicon)
        if proposition is not None:
            meaning = Meaning(
                "yes-no-question", SpeechAct.QUESTION, TaskFamily.EXPLAIN,
                proposition.subject, proposition.relation, proposition.object,
                proposition.polarity, question_kind="yes_no",
                source_span=_span(tokens),
            )
            return LanguageParse(ParseStatus.PARSED, text, all_tokens, meaning,
                                 _make_intent(text, meaning),
                                 "lexical yes/no question parsed")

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
    action_map = {form.casefold(): family for form, family in lexicon.action_forms}
    if (tokens[0].normalized in action_map and len(tokens) > 1
            and not any(t.normalized in {"and", "or", "but"} for t in tokens[1:])):
        action = tokens[0].normalized
        target = _phrase(tokens[1:])
        meaning = Meaning("imperative", SpeechAct.REQUEST, action_map[action],
                          action=action, target=target, source_span=_span(tokens))
        return LanguageParse(ParseStatus.PARSED, text, all_tokens, meaning,
                             _make_intent(text, meaning), "imperative parsed")

    proposition = _proposition(tokens, _span(tokens), lexicon)
    if proposition:
        return LanguageParse(ParseStatus.PARSED, text, all_tokens, proposition,
                             _make_intent(text, proposition),
                             "relational proposition parsed")
    return _abstain(text, all_tokens, "utterance is outside the measured controlled grammar")


def _abstain(text: str, tokens: tuple[Token, ...], reason: str) -> LanguageParse:
    intent = resolve_intent(text, ())
    return LanguageParse(ParseStatus.ABSTAINED, text, tokens, None, intent, reason)


__all__ = ["DEFAULT_LEXICON", "EnglishConstructionFeatures", "LanguageLexicon", "LanguageParse", "analyse_english_constructions", "load_language_lexicon", "Meaning", "ParseStatus", "Token",
           "parse_controlled_utterance", "tokenize"]
