# F2 controlled compositional language slice

**Status:** Implemented as a bounded first slice; CI verification pending.
**Module:** `gaifia/language_frontend.py`
**Tests:** `tests/test_language_frontend.py`

## What is implemented

The front end tokenizes text while preserving exact character offsets, then
parses a small explicit construction grammar into typed meaning records:

- relational propositions with open-class argument phrases;
- scoped positive/negative propositions;
- wh-questions and yes/no questions;
- explicit request constructions (explain, describe, define, why, compare,
  calculate, classify);
- two-clause conditionals with independent antecedent/consequence scope.

Successful parses produce a G34 intent candidate with source evidence spans.
Intent resolution still grants no execution permission. Unsupported or
underspecified constructions abstain instead of being forced into a meaning.

## What this does not establish

This is not general-English understanding, a learned tokenizer, a broad
lexicon, a full grammar, dialogue-state tracking, reference resolution,
semantic-role induction, or calibrated confidence. Open-class phrases are
preserved as strings; their real-world meanings are not inferred. The action
lexicon and construction inventory are hand-authored scaffolding. It does not
execute tools or authorize actions.

## Acceptance tests

The test suite covers token offsets, open-class phrase composition, negation
minimal pairs, yes/no versus declarative speech acts, wh-questions, explicit
requests, conditional scope, unsupported-input abstention, and the invariant
that interpretation never grants permission.

## Next required work

1. Replace phrase-string placeholders with typed lexical/constructional
   records and a versioned lexicon that can be learned from contrastive
   teaching episodes.
2. Add determiner, number, tense/aspect, quantifier, argument-role and
   anaphora constructions without weakening abstention.
3. Add multi-turn discourse context with explicit reference candidates.
4. Evaluate minimal pairs, paraphrases, distractors, ambiguity and held-out
   lexical substitutions across independent task families.
5. Connect validated meaning records to the shared memory/consolidation
   lifecycle only after provenance, revision and dependency semantics are
   enforced.
