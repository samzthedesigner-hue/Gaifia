# G47 — Experience-to-Representation Construction

**Status:** Implemented and regression-verified in G0-G53 run 53012135465 (392 tests passed).

## Question

Can Gaifia derive a useful representation from ordered experience records, rather than receiving a precomputed feature table? G47 tests this narrow step with event episodes.

## Mechanism

Each episode contains ordered events with an event ID, integer timestamp, actor token and action token. The representation constructor derives fixed structural descriptors:

- event count, actor count and action diversity;
- repeated-action count and adjacent action-transition count;
- elapsed duration;
- whether one actor performed every event;
- whether the first action token recurs at the end.

These descriptors are computed from event traces using one fixed, deterministic transformation. They do not depend on the natural-language meaning of actor/action tokens. The derived observations are passed to G46: training constructs/selects, validation chooses, and a globally disjoint final-test partition evaluates the frozen result once.

The constructor enforces chronological order, unique event IDs within an episode, strictly increasing timestamps, globally disjoint episode IDs and explicit candidate/step budgets. Budget exhaustion returns an incomplete result and does not masquerade as a failed concept.

## Evidence boundary

G47 is a first rawer-experience adapter, not unsupervised cognition. The event schema and descriptors are designed by humans; labels are supplied; the operator family is fixed; and G46/G45/G41 still perform bounded symbolic selection. It does not infer event semantics, goals, causal links, hidden state, temporal grammar, or natural-language meaning. It does not learn new descriptor operators or promote concepts into semantic memory.

The action and actor strings are treated as opaque symbols. Renaming them while preserving the trace structure should preserve derived features and evaluation outcomes. A caller remains responsible for label provenance, episode independence, representative sampling and source reliability. Digests and disjoint IDs cannot prove these properties.

## Why this milestone matters

G47 crosses a useful engineering boundary: a learner-facing representation can now be derived directly from an ordered experience record, rather than requiring a caller to hand-author every scalar feature. The representation grammar remains fixed, so this is not yet autonomous representation invention. The next research gate should test whether competing temporal abstractions can be proposed and falsified from event streams, and whether those abstractions transfer across task families without leaking labels or identities.
