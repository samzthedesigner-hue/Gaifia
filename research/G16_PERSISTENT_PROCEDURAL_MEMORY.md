# G16 — Validated procedural memory across restarts

**Status:** Implemented and verified in GitHub Actions run 52143512978; all 93 repository tests passed, including six G16 tests. Test step: 3.456 seconds.

## Research question

Can a procedure learned from examples be independently validated, committed to persistent cognitive state, recovered after restart, and applied to new inputs without importing or executing generated host-language code?

## Mechanism

G16 connects the G14 arithmetic learner to the G15 persistent cognitive store:
1. Induce a candidate only from training examples.
2. Require separate, disjoint validation inputs.
3. Promote only a unique minimum-complexity exact training fit that passes every validation example.
4. Store the expression as structured data with grammar version, validation metadata and provenance.
5. Reopen the store and interpret the stored expression through the restricted G14 evaluator.
6. Refuse execution if the record is missing, inactive, unvalidated, malformed or uses an unsupported grammar version.

No arbitrary Python code is generated or executed. Retraction uses the existing versioned record-status mechanism.

## Tests

Six tests cover:
- validated procedure survives restart and transfers to unseen inputs;
- validation failure does not write a record;
- train/validation overlap is rejected;
- ambiguous training evidence is not promoted;
- retracted procedures cannot execute;
- malformed stored expressions are rejected.

**Verified CI:** run 52143512978; 93 tests passed, 0 failed; test step 3.456 seconds.\n\n## Boundaries

This is a narrow arithmetic procedural-memory integration, not a complete shared memory architecture. It does not yet persist relational rules through the same promotion interface, automatically detect downstream dependency invalidation, consolidate episodes, or learn a new grammar. Validation is finite and grammar-relative. The arithmetic grammar remains supplied and tiny.

## Architectural implication

G16 tests a critical integration seam: learned competence becomes durable, provenance-bearing state rather than a transient candidate object. A future shared procedure interface must preserve representation-specific validators while offering common lifecycle operations such as propose, validate, commit, execute, suspend and revise.

## Training status

G16 is algorithmic procedure learning and persistence, not neural-weight training. It is not a readiness declaration. Next, test cross-representation procedure storage/revision and broader multi-seed transfer before beginning a larger training curriculum.
