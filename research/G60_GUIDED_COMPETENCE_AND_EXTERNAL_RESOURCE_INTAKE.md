# G60 — Guided Competence Learning

**Status:** implemented and verified in GitHub Actions run 444 (440 tests; all configured benchmark/session steps passed).

G60 adds a typed demonstration-and-correction path over the G56/G58 governed curriculum. A demonstration is linked to a pinned training experience and contains a task intent label, bounded step labels, explanatory text and typed relational evidence. A correction must reference an existing demonstration, identify a reviewer and provide a non-contradictory corrected target set. Corrected labels replace the demonstration labels; the old labels are not silently retained as truth.

Acquisition is delegated to G58, which in turn uses the existing G31/G32 induction, held-out validation, persistence and restart replay. Demonstrations are restricted to the training partition; G58 validation evidence remains held out. This is a structured SFT-equivalent mechanism, not general natural-language instruction tuning: prose is retained as provenance/explanation and is not parsed into procedures or executed.

## External resource link intake

The companion external-resource intake accepts HTTPS links to websites, datasets, documentation, papers and repositories. It stores an inert, deduplicated submission record in the cognitive store with status `pending_review`. It does not fetch remote content or make it training-eligible. This is intentional: a public URL does not establish licence permission, privacy clearance, safety, data quality or provenance. A later reviewed ingestion stage must fetch bounded content, verify redirects/host safety, licence and terms, content digest, parser, group identity and train/validation/test separation before acquisition.

## Verification boundary

Unit tests cover successful guided acquisition, correction handling, train/validation leakage rejection, inert link registration, deduplication and unsafe URL rejection. The implementation must not be marked verified until the full GitHub Actions regression and benchmark workflow passes.


## Verification result

GitHub Actions run 433 (commit `4c8809f82daf6f2def868f87f13e5d3a9db3fa1e`) completed successfully. The deterministic regression suite reported **440 passed in 2.73s**; G19, G20, G21, G22, G23 and the bounded G27 session step also completed successfully.
