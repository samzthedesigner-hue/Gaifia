# G22 — Source drift and correlated-error detection

**Status:** Implemented and verified. GitHub Actions run [52148992436](https://github.com/samzthedesigner-hue/Gaifia/actions/runs/52148992436) passed 123 tests and all G19–G22 benchmark stages.

## Question
Can source reliability be treated as time- and context-dependent rather than a permanent score? Can Gaifia detect pairs of sources that repeatedly make the same incorrect claim on the same verified anchors?

## Implementation
- Compares reliability estimates on disjoint early and recent anchor windows.
- Reports per-source early/recent smoothed accuracy, change, sample counts and a configurable drift flag.
- Detects pairs with repeated *shared incorrect labels* on the same labelled anchors. Shared correctness alone does not create a link.
- Provides a deterministic synthetic diagnostic with a stable source, a source whose accuracy degrades over time, and two sources driven by a common error shock.
- Uses anchor labels only; no task labels enter the estimates.

## Measured synthetic diagnostic\n\nThe default CI run used 30 seeds × 40 anchors per seed (1,200 anchor observations), split into 600 early and 600 recent observations per source. The intentionally degrading source fell from 0.935 early smoothed accuracy to 0.518 recently and was flagged (change −0.417). The stable source changed by −0.010 and was not flagged. The two common-shock sources had a shared-error overlap score of 1.00 and were linked; other source pairs were not linked (largest non-pair score approximately 0.207). This is a controlled generator check, not proof of real-world collusion detection.\n\n## Tests
Five tests cover drift detection, shared-error detection, independent opposite errors, disjoint-window enforcement and reproducibility.

## Defects exposed and corrected\n\n- The first G22 detector implementation had an undefined anchor-truth variable; CI exposed it and it was corrected.\n- The next run exposed an unsuitable shared-error denominator: dividing by all comparable items made common errors look rare when sources were mostly correct. The detector now normalizes shared incorrect observations by the union of the two sources' errors. This is a pairwise overlap diagnostic, not a causal dependence estimate.\n- The synthetic generator initially drew separate error shocks for the two intended correlated sources. It was corrected to draw one shared per-item shock.\n\nThe corrected full run passed 123 tests and all four benchmark stages.\n\n## Limits
This is a diagnostic, not a full correlated-source correction algorithm. Pairwise shared-error rates can miss more complex groups, conditional dependence, collusion that avoids anchors, or changing error patterns between sparse anchors. A drift flag does not itself determine whether to discard, invert or down-weight a source. Small windows produce noisy estimates; uncertainty intervals and minimum evidence thresholds remain future work.

## Next gate
G23 should test whether time/context-specific profiles and detected source groups improve decisions under sparse anchors and deceptive anchor behaviour. Compare static weighting, recent-window weighting, group-aware aggregation, majority, best-single-source and abstention. Keep a final untouched evaluation partition.
