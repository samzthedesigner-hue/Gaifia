# G18 — Robust active inquiry under noisy, missing and shifted evidence

**Status:** Research protocol drafted; not implemented or tested.

## Question

Does Gaifia's disagreement-guided inquiry strategy select useful evidence reliably when observations are noisy, incomplete, or drawn from a changed environment, rather than only on one clean finite problem?

## Hypothesis

Selecting queries that partition the remaining hypothesis set should reduce the number of oracle queries needed to identify a supported hypothesis compared with random selection. That advantage may shrink or reverse under noisy labels, missing answers, poor hypothesis coverage, or distribution shift. The system must detect these conditions rather than report false certainty.

## Experimental worlds

Generate deterministic, seeded finite relational worlds from several independently parameterized families:
- Linear and branching relational structures.
- Shared-property / classification worlds.
- Small causal worlds with explicit intervention labels (not correlation-only labels).

For each world, generate a hidden target, a candidate hypothesis set, queryable cases and a disjoint final test set. Vary world size, relation density, candidate-set size and target complexity. Candidate hypotheses must sometimes omit the true target to test misspecification.

## Evidence conditions

Run separate controlled conditions:
1. Clean complete labels.
2. Symmetric label noise at multiple rates.
3. Missing oracle responses at multiple rates.
4. Contradictory observations and repeated queries.
5. Distribution shift between inquiry and final evaluation.
6. Combined noise + missingness + shift.
7. Misspecified hypothesis sets with no exact candidate.

Never silently convert a missing answer into a negative label. Track each answer's source, query, confidence/reliability assumption and world/phase.

## Strategies / baselines

Compare under identical worlds and query budgets:
- Uniform random query selection.
- Current hypothesis-disagreement selection.
- Uncertainty-only selection where candidate support can be estimated.
- A simple information-gain / expected partition-balance strategy.
- Oracle-best query as an upper bound only (not deployable).

Use paired seeds and report distributions, not only averages.

## Required metrics

- Queries to identify the target when identifiable.
- Held-out accuracy, precision, recall and calibration.
- False-certainty rate when no candidate is adequate.
- Abstention / unresolved rate.
- Robustness as noise, missingness and shift increase.
- Query diversity and repeated-query waste.
- Resource use: candidates evaluated, inference steps, wall time.
- Performance against random baseline with paired confidence intervals or a suitable nonparametric paired test.

## Required controls

- The inquiry strategy receives only revealed answers.
- Final test labels never enter candidate scoring or query selection.
- Missing responses remain explicitly missing.
- Repeated or contradictory labels are handled according to a declared evidence policy.
- Candidate-set misspecification must trigger unresolved/expand-hypothesis behavior, not forced selection.
- Incomplete searches and exhausted budgets cannot produce a winner.
- Include a memorization / majority-label baseline where appropriate.

## Pass criteria

G18 passes only if:
1. Disagreement or information-gain selection beats random on query efficiency across multiple independent clean worlds.
2. It does not gain that advantage by leaking hidden labels or test data.
3. Under noise, missingness and shift, the system's uncertainty/abstention behavior is measurably safer than forced selection.
4. Misspecified candidate sets are detected or remain unresolved rather than confidently selecting a wrong hypothesis.
5. All results are reproducible from stored seeds and the full regression suite remains green.

A failure to beat random under a condition is a valid result. Revise or narrow the strategy rather than tuning only to the benchmark.

## Boundaries

This remains controlled synthetic inquiry, not open-world curiosity, natural-language question generation, autonomous scientific discovery, or proof of intelligence. A pass demonstrates a more robust evidence-acquisition policy only.
