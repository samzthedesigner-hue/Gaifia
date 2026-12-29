# G45 — Autonomous Representation Construction (bounded prototype)

## Goal
Test whether Gaifia can construct a useful intermediate representation when
the original feature dimensions do not expose a target distinction.

## Implemented mechanism
- Starts from typed, structured feature observations.
- Constructs pairwise equality relations for same-typed features and pairwise
  ordering relations for numeric features.
- Uses a deterministic feature identity derived from the source feature pair
  and operator.
- Applies the exact same derived transformation to held-out observations.
- Evaluates the original and constructed feature spaces with G41's
  contrastive learner, sharing explicit computational budgets.
- Selects only a completed representation with at least one hypothesis that
  fits training and generalizes exactly to the disjoint held-out examples.
- Preserves failed and incomplete representation evaluations; no unsupported
  representation is selected.

## Evidence boundary
This is a narrow representation-construction experiment over caller-supplied
scalar features and labels. It does not parse raw language, discover feature
semantics, invent arbitrary operators, infer causality, validate label
provenance, or establish that the selected representation is meaningful
outside the supplied task. Held-out identity disjointness is enforced, but
independence and representativeness remain caller responsibilities.

G45 can persist a completed candidate as a `representation_candidate` record
through `persist_representation_proposal`. The record retains the derived
feature definitions, hypothesis conditions, entity IDs, train/held-out
digests, task family and source provenance. Repeated identical proposals are
idempotent. The record explicitly sets promotion and execution to
`not_authorized`; persistence is not semantic-memory promotion and does not
make the representation executable. It is not yet an integrated autonomous
concept learner.

## Next research gate
Expand representation families beyond pairwise relations, then test
cross-task/domain transfer with independently sourced examples. Connect
successful proposals to a transactional, reviewable memory lifecycle only
after provenance and independent validation are available.
