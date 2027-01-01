# Gaifia phone-side structured training input

All dataset bytes are downloaded, staged, interpreted and learned on the Android device. GitHub Actions is build-only and never runs training.

## Admission sequence

1. Discover dataset metadata and pin its immutable revision.
2. Review explicit licence, owner, provenance, quality, privacy and benchmark contamination.
3. Download a bounded JSONL file into app-private storage.
4. Normalize and hash it through G25/G33.
5. Register the staged payload in DACS and verify its digest while streaming.
6. Invoke only a registered learner adapter.
7. Store source experience, candidate, validation evidence, procedure and checkpoint in the shared cognitive state.
8. Resume from the dataset-specific session journal after interruption.

A staged record is not learned knowledge. Unsupported records remain rejected or provisional observations.

## Supported task records

The JSONL file is normalized by G33. Its `content` field must contain a JSON object with one of the following task types.

### Binary arithmetic

Each row is one example:

```json
{"task_type":"arithmetic","task_id":"addition-v1","x":12,"y":9,"output":21}
```

Rows sharing a `task_id` form one task. Each row must have a meaningful `group_id`; G25 assigns whole groups to train or validation so a group cannot cross the split. At least four usable examples are required; more independent groups are strongly preferred.

### N-ary integer expression

```json
{"task_type":"nary_integer_expression","task_id":"sum-three-v1","inputs":[12,9,4],"output":25}
```

Rows sharing a task ID are group-split by G25. Input arity must remain consistent. The registered n-ary induction lifecycle performs candidate search, held-out validation, promotion, restart replay and rollback on disagreement.

### Relational chain or branching episode

One JSON object contains a complete labelled episode:

```json
{
  "task_type":"relational_chain",
  "task_id":"city-country-v1",
  "target_predicate":"city_in_country",
  "training_facts":[],
  "training_positive":[],
  "training_negative":[],
  "validation_facts":[],
  "validation_positive":[],
  "validation_negative":[],
  "min_body_length":2,
  "max_body_length":2
}
```

Atoms use the same typed shape as Gaifia's cognitive records: `{"predicate":"located_in","arguments":[{"name":"city_a","type_name":"city"},{"name":"state_a","type_name":"state"}]}`. Train and validation entities must be disjoint. Labelled positive/negative groups must be disjoint. The branching adapter additionally checks target-predicate leakage and connected rule structure.

## Safety and scope

- Only these registered task types are consumed by the staged-data learner today.
- Arbitrary prose is not automatically understood. Unsupported language rows are not promoted.
- Python source is parsed as syntax data only; imported code is never executed.
- Programming, physics, biology, history, law, geography, economics and other domains may use the relational adapter only when supplied as explicit typed relation episodes. This does not amount to full subject-matter mastery.
- A green dataset-import result is not a training result. A green training result is not a G0-G6 qualification result.
- The 350M nominal design target is metadata only and is not an intelligence metric. The runtime does not allocate dummy neural weights.

## Device execution

The Android foreground service executes one bounded episode at a time, shares the durable cognitive store, records CPU/heap/resource metrics, and pauses on severe thermal state, Android low-memory pressure, low battery while unplugged, or a user pause request. The session journal and cognitive store are app-private and restart-safe.


## Additional bounded adapters connected to the staged learner

The staged training entry point also dispatches two narrow, validated task types through `phone_training_adapters.py`:

### Controlled-language construction checks

A row uses `task_type: "language_construction"`, `task_id`, `utterance`, and the expected parsed fields: `construction`, `speech_act`, `task_family`, `subject`, `relation`, `object`, `polarity`, `question_kind`, `target`, and `action`. Fields that do not apply must be explicit JSON nulls. It is split by source group, run through the existing controlled grammar, and promoted only if both training and held-out examples match exactly. This validates the current grammar; it does not expand it into general English comprehension.

### Python static-structure checks

A row uses `task_type: "python_structure"`, `task_id`, `source`, and an `expected` object containing `node_count`, `function_count`, `class_count`, `call_count`, `loop_count`, and `conditional_count`. Source is parsed as AST data and never executed. Promotion requires exact held-out agreement. This validates bounded syntax-structure analysis; it does not teach code generation, debugging, or general software engineering.

Both adapters consume the existing hash-verified DACS stream and write only validated competence evidence into the shared cognitive store. Unsupported rows remain unlearned. These adapters currently operate on already-staged rows; provider-side direct streaming without a local dataset copy remains a separate required integration before the no-dataset-download workflow is complete.
