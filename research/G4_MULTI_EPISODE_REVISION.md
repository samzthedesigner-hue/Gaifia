# G4 — Multi-Episode Counterexample-Guided Revision

**Status:** In-memory revision session implemented; 35-test G0-G4 suite passed in GitHub Actions run 20 on 2026-12-27.

## Objective

Test whether a candidate rule that fits an initial teaching episode can be challenged by later evidence, re-evaluated against accumulated experience, and explicitly invalidated rather than being treated as permanent truth.

## Implementation

G4 extends the bounded G3 learner with an in-memory InductionSession:
- Each episode adds background facts and labelled positive/negative examples.
- Evidence is accumulated across episodes.
- Candidate rules are regenerated and scored against all accumulated labels.
- RevisionEvent records prior acceptable candidate IDs, retained IDs, invalidated IDs, and newly acceptable IDs.
- Contradictory labels are rejected.
- An invalid episode is not committed to session state.
- Candidate search still uses the same bounded two-link grammar and explicit resource budget.

## Tests

- T115: a later negative counterexample invalidates a previously acceptable two-link rule.
- T116: contradictory labels across episodes are rejected.
- T117: new episodes preserve and combine prior evidence.
- T118: invalid episodes do not mutate the session.
- T119: an incomplete/budget-exhausted episode cannot invalidate a previously acceptable rule or commit partial evidence.

GitHub Actions run 17 checked out commit 24a5b07b44a03fa7461c06f58dd65e50cf91c9ac and reported 34 tests run, OK. The suite includes the G0, G1, G2 and G3 tests.

## Important limitations

- Session state is in memory only; restart loses the accumulated episodes.
- This is re-induction over the accumulated finite grammar, not general concept revision or unrestricted program learning.
- There is no durable provenance transaction, rollback store, proof-support tracking, or automatic promotion.
- Candidate invalidation means it no longer fits the current labelled evidence under the current evaluation criteria; it does not prove the replacement hypothesis is universally true.
- The test uses a synthetic relational counterexample. Broader generated curricula and independent splits remain necessary.

## Next

1. Add generated/adversarial curricula with train/validation/test separation.
2. Measure candidate-search scaling and memory growth.
3. Add durable, provenance-linked episode and candidate records with atomic commit/rollback.
4. Expand the hypothesis language only when held-out tests show the current grammar is insufficient.


The revision API returns an explicit uncommitted event when candidate search is incomplete. It preserves the prior accepted candidate set and does not increment the committed episode count.


Latest CI evidence: run 20 (52112557178) passed all 35 tests, including T119, against the commit containing the incomplete-session safety fix.
