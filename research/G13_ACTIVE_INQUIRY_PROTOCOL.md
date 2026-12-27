# G13 research protocol — cost-sensitive active inquiry

**Status:** Design stage; implementation and CI verification have not started.

## Research question

Given several competing abstraction hypotheses and a limited budget for requesting labels, can Gaifia choose the next example to label so that the resulting learned abstraction generalizes better than if it requested examples randomly?

This tests whether evidence acquisition itself can become a learned cognitive capability, rather than relying on a human to supply all useful positive and negative labels.

## Benchmark design

Create deterministic generated environments with multiple recurring typed motifs, including:
- a genuinely predictive motif;
- a high-frequency distractor;
- a low-frequency but highly discriminative motif;
- overlapping motifs that create ambiguous predictions;
- later test variants with noisy labels, missing observations and a shifted motif distribution.

Generate a fixed pool of candidate endpoint pairs and their ground-truth labels. Keep the labels hidden from every query-selection policy. Reveal a label only after the policy selects that pair. Reserve disjoint entities and environments for final evaluation.

## Policies to compare

1. **Random:** uniformly choose an unlabelled query.
2. **Uncertainty:** choose a query for which the current candidate predictions are least decisive or most evenly split.
3. **Disagreement:** choose the query on which competing candidate hypotheses disagree most.
4. **Oracle upper bound (evaluation only):** may use hidden labels to estimate an unattainable ceiling; it must never be used as a deployable policy or as evidence of Gaifia's capability.

All policies receive the same initial revealed labels, candidate set, query budget and computational budget. Use multiple deterministic seeds and report per-seed results, not only averages.

## Measurements

- Held-out precision, recall and F1 after each query and at the final query budget.
- Area under the learning curve (performance versus labels acquired).
- Number of queries required to reach a fixed target score, if reached.
- Query diversity and repeated/near-duplicate selection.
- Candidate uncertainty/disagreement calibration where measurable.
- Candidate-generation and query-selection operation counts, wall time and peak memory.
- Incomplete/aborted runs and reasons.

## Leakage and validity controls

- Query policies receive only observations, candidate hypotheses, and labels already revealed.
- Hidden labels are stored separately and accessed only by the benchmark evaluator after a query is selected.
- The query selector must not inspect test labels, future episodes or oracle outputs.
- Candidate selection and thresholds are frozen before final held-out evaluation.
- Include random and simple uncertainty baselines; do not compare against a deliberately weak memorizer alone.
- Add ablations to isolate whether gains come from disagreement, uncertainty, motif support or query diversity.
- Run multiple seeds and publish exact seeds, generated data parameters and query traces.

## Pass criteria

Do not call active inquiry useful merely because it executes or beats one random seed. Require:
- reproducible improvement over random selection at equal label and compute budgets;
- improvement on held-out entities and at least two distinct generated task families;
- no access to hidden labels before evaluation;
- robustness checks under at least one noisy-label and one distribution-shift condition;
- explicit budget-exhaustion behavior with no partial result silently promoted;
- a measured cost/benefit trade-off showing whether better query choices justify their overhead.

If these criteria fail, retain the result as a negative finding and revise or reject the selection policy.

## Why G13 follows G12

G11 showed that repeated structure can be nominated from observations. G12 showed that supplied contrastive labels can distinguish a useful motif from a frequent distractor and can revise a proposal after a counterexample. G13 asks the next architectural question: can Gaifia decide which contrastive evidence to acquire next?

## What G13 will not establish

Even a successful G13 result would not establish open-ended curiosity, autonomous scientific discovery, natural-language understanding, causal reasoning or general intelligence. It would establish a bounded evidence-selection capability in the tested benchmark.
