# F2 controlled compositional language slice

**Status:** Expanded bounded lexical/construction slice; not general-English understanding; CI verification pending.
**Module:** `gaifia/language_frontend.py`
**Tests:** `tests/test_language_frontend.py`

## What is implemented

The front end tokenizes text while preserving exact character offsets, then
parses explicit construction patterns into typed meaning records. The current
inventory is now supplied through an extensible, bounded `LanguageLexicon`
rather than a single fixed relation/action set:

- relational propositions with open-class argument phrases and multiword relation patterns;\n- common inflected relation forms normalized to canonical relation labels;\n- lexical-verb yes/no questions using do/does/did auxiliaries;\n- an expanded task-action inventory for investigation, computation, creation, transformation and retrieval;\n- caller-supplied domain vocabulary additions without editing parser code;\n- training-only induction of relation patterns from explicitly annotated subject/relation/object examples, held-out validation, durable lexicon records and runtime reload through the shared cognitive store;
- scoped positive/negative propositions;
- wh-questions and yes/no questions;
- explicit request constructions (explain, describe, define, why, compare,
  calculate, classify);
- two-clause conditionals with independent antecedent/consequence scope.

Successful parses produce a G34 intent candidate with source evidence spans.
Intent resolution still grants no execution permission. Unsupported or
underspecified constructions abstain instead of being forced into a meaning.

## What this does not establish

This is still not general-English understanding, a learned tokenizer, a full
grammar, semantic-role induction, or calibrated confidence. The default
lexicon is hand-authored scaffolding; only the bounded relation-pattern learner is now trained from reviewed language-construction records and held-out validated; the broader lexicon is not yet learned or consolidated from all provider data. Open-class phrases are preserved
as strings and their real-world meanings are not inferred. Determiners,
number agreement, tense/aspect interpretation, modality, quantification,
passives, coordination, subordination, pragmatics, broad discourse and
paraphrase resolution remain incomplete. The parser does not execute tools or
authorize actions.

## Acceptance tests

The test suite covers token offsets, open-class phrase composition, negation
minimal pairs, yes/no versus declarative speech acts, wh-questions, explicit
requests, conditional scope, unsupported-input abstention, and the invariant
that interpretation never grants permission.

## Next required work

1. Replace phrase-string placeholders with typed lexical/constructional
   records and a versioned lexicon learned from reviewed contrastive episodes.
2. Add determiner, number, tense/aspect, modality, quantifier, argument-role,
   passive, coordination and subordination constructions without weakening abstention.
3. Expand dialogue context, reference resolution, discourse relations and pragmatic interpretation.
4. Evaluate minimal pairs, paraphrases, distractors, ambiguity and held-out
   lexical substitutions across independent task families and domains.
5. Connect validated meaning records to shared memory/consolidation only after
   provenance, revision and dependency semantics are enforced.
