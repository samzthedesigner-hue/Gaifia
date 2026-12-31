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

### Plain-text lexical corpus

Plain text and ordinary text files are admitted as lexical corpora without requiring JSONL annotations. Each non-empty line becomes a provenance-bearing experience. The learner performs a deterministic group-disjoint split, builds bounded token and bigram distributions from training documents, and measures held-out token/bigram coverage before storing a versioned `lexical_construction` record. The lexical profile can later inform the lexical specialist during source interpretation. This is real lexical distribution learning, but frequency/co-occurrence alone is not semantic understanding and is not counted as broad language mastery.
### Learned language construction

Raw prose is ingested as a provenance-linked observation and is not automatically labelled as language mastery. For trainable language examples, use the registered `language_construction` JSONL adapter with explicit character offsets:

```json
{
  "task_type":"language_construction",
  "task_id":"simple-transitive-v1",
  "text":"Birds eat seeds.",
  "spans":{"subject":[0,5],"relation":[6,9],"object":[10,15]},
  "speech_act":"statement",
  "polarity":true
}
```

Rows with the same task ID form one construction. At least four examples are required, and the outer `group_id` values must support a group-disjoint training/validation split. Training examples must share one slot template; the held-out example must match the template and the semantic labels. Only then is a versioned provisional construction stored. Later input can be parsed against the learned template; multiple matching constructions cause an ambiguity result rather than a guess. This is a bounded construction learner, not a claim of complete English fluency.
### Safe procedure traces

Use `procedure_trace` for successful execution traces from known, trusted operations. Each task requires independent groups, positive training traces, positive held-out traces and negative near-misses. The first on-device registry includes only deterministic integer/text operations (`add_int`, `multiply_int`, `subtract_int`, `concat_text`, `lower_text`). Example row:

```json
{
  "task_type":"procedure_trace",
  "task_id":"add-two-v1",
  "input":{"left":4,"right":7},
  "steps":[{"operation_id":"add_int","inputs":{"left":"$input.left","right":"$input.right"},"observed_output":11}],
  "expected_output":11,
  "negative":false
}
```

Near-miss rows set `negative:true` and carry an expected result that the trusted replay must reject, or a structurally different operation sequence. Imported code is never executed. Only a validated procedure record is committed, and execution is limited to the fixed trusted registry. This is the first safe trace-induction adapter, not unrestricted program synthesis.
### Representation learning examples

To train representation development, provide `representation_examples` rows with a stable entity ID, a boolean label, and a non-empty typed feature object. The adapter creates three group-disjoint partitions: training, validation/selection, and a sealed final test. The final test is never supplied to the representation selector. Only a complete sealed evaluation is stored as a validated provisional representation record.

```json
{"task_type":"representation_examples","task_id":"score-concept-v1","entity_id":"sample-17","label":true,"features":{"score":12,"baseline":1}}
```

At least ten independent groups are required, and each partition must contain both labels and a shared feature schema. A successful result records the validation and final-test digests, accuracy and error IDs. It does not grant execution permission or prove universal transfer.
## Safety and scope

- Only these registered task types are consumed by the staged-data learner today.
- Arbitrary prose is not automatically understood. Unsupported language rows are not promoted.
- Python source is parsed as syntax data only; imported code is never executed.
- Programming, physics, biology, history, law, geography, economics and other domains may use the relational adapter only when supplied as explicit typed relation episodes. This does not amount to full subject-matter mastery.
- A green dataset-import result is not a training result. A green training result is not a G0-G6 qualification result.
- The 350M nominal design target is metadata only and is not an intelligence metric. The runtime does not allocate dummy neural weights.

## Device execution

The Android foreground service executes one bounded episode at a time, shares the durable cognitive store, records CPU/heap/resource metrics, and pauses on severe thermal state, Android low-memory pressure, low battery while unplugged, or a user pause request. The session journal and cognitive store are app-private and restart-safe.
