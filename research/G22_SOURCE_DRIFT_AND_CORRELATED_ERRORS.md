# G22 — Source drift and correlated-error detection

**Status:** Implementation committed; CI verification pending.

## Question
Can source reliability be treated as time- and context-dependent rather than a permanent score? Can Gaifia detect pairs of sources that repeatedly make the same incorrect claim on the same verified anchors?

## Implementation
- Compares reliability estimates on disjoint early and recent anchor windows.
- Reports per-source early/recent smoothed accuracy, change, sample counts and a configurable drift flag.
- Detects pairs with repeated *shared incorrect labels* on the same labelled anchors. Shared correctness alone does not create a link.
- Provides a deterministic synthetic diagnostic with a stable source, a source whose accuracy degrades over time, and two sources driven by a common error shock.
- Uses anchor labels only; no task labels enter the estimates.

## Tests
Five tests cover drift detection, shared-error detection, independent opposite errors, disjoint-window enforcement and reproducibility.

## Limits
This is a diagnostic, not a full correlated-source correction algorithm. Pairwise shared-error rates can miss more complex groups, conditional dependence, collusion that avoids anchors, or changing error patterns between sparse anchors. A drift flag does not itself determine whether to discard, invert or down-weight a source. Small windows produce noisy estimates; uncertainty intervals and minimum evidence thresholds remain future work.

## Next gate
G23 should test whether time/context-specific profiles and detected source groups improve decisions under sparse anchors and deceptive anchor behaviour. Compare static weighting, recent-window weighting, group-aware aggregation, majority, best-single-source and abstention. Keep a final untouched evaluation partition.
