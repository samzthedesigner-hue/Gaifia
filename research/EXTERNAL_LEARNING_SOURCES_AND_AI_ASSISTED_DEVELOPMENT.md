# External Learning Sources and AI-Assisted Cognitive Development

**Date:** 2026-12-26  
**Status:** Research and architecture specification; no dataset has been imported and no Gaifia learning run has occurred.  
**Scope:** Add optional, source-independent learning-data acquisition to the existing unified cognitive architecture. Hugging Face is the first planned dataset catalogue, not a required runtime dependency.

## 1. Executive decision

Gaifia will support multiple interchangeable learning sources:

1. **Curated public datasets**, initially discoverable through the Hugging Face Hub.
2. **Human teaching**, corrections, examples, and user-provided material.
3. **Optional AI-assisted teaching**, where an external model may propose explanations, examples, counterexamples, curricula, or critiques.
4. **Gaifia's own experience**, including attempts, prediction errors, corrections, and successful task traces.

All sources feed the same internal acquisition and learning lifecycle. The source does not determine whether information is true or whether a candidate is accepted.

**External AI is optional. Hugging Face is optional. Network access is optional.** Once validated cognitive state and the runtime are available locally, basic inference and the declared local learning capabilities must not depend on either service.

No pretrained model weights, model inference endpoint, neural network, or LLM API may become part of Gaifia's core intelligence through this work. This document concerns datasets and teaching material, not importing pretrained models.

## 2. What Hugging Face provides

The Hugging Face Hub hosts dataset repositories in multiple formats, including Parquet, CSV/TSV, JSON/JSONL, Arrow, text, and multimodal files. Its dataset viewer exposes metadata, splits, previews, statistics, and Parquet access for supported repositories. The Hub's dataset tooling supports streaming so a consumer can inspect or process a bounded portion without downloading an entire large dataset.

Official references:
- [Hugging Face Datasets Hub](https://huggingface.co/datasets)
- [Dataset repository structure and supported files](https://huggingface.co/docs/hub/en/datasets-adding)
- [Streaming datasets](https://huggingface.co/docs/datasets/main/en/stream)
- [Hub streaming documentation](https://huggingface.co/docs/hub/en/datasets-streaming)
- [Dataset Viewer API quickstart](https://huggingface.co/docs/dataset-viewer/en/quick_start)
- [Dataset Viewer and Parquet access](https://huggingface.co/docs/hub/en/data-studio)
- [Dataset loading and integrity checks](https://huggingface.co/docs/datasets/about_dataset_load)
- [Hugging Face CLI dataset discovery](https://huggingface.co/docs/huggingface_hub/en/guides/cli)

The Dataset Viewer API can check dataset validity, list configurations/splits, preview or retrieve rows, and expose Parquet files. Public viewer endpoints can be used without an account in supported cases; private or gated datasets require authorized access. Dataset streaming is useful for low-bandwidth and low-disk workflows, but it does not make processing free: every row still costs network, CPU, memory, and validation time.

The Hub is a catalogue and hosting platform, not a blanket quality, accuracy, safety, or licensing guarantee. Each dataset must be evaluated independently.

## 3. Dataset domains and learning targets

The first discovery catalogue should cover these domains, but it must not assume that every dataset in a domain teaches the same competence.

| Domain | Candidate material | Gaifia learning targets |
|---|---|---|
| Language | Definitions, examples, grammar, dialogue, reading comprehension | Lexical senses, constructions, reference, compositional interpretation |
| Mathematics | Arithmetic, algebra, word problems, proofs, constraints | Mathematical objects, operations, derivations, problem procedures |
| Logic | Deduction, puzzles, classification, relations | Typed relations, inference patterns, counterexample handling |
| Programming | Exercises, specifications, code, tests, debugging cases | Algorithms, decomposition, program semantics, test-driven revision |
| Science | Explanations, observations, experiments, domain concepts | Concepts, mechanisms, evidence, causal hypotheses with explicit support |
| Stories | Narratives, dialogue, events, character goals | Temporal/event structure, intentions as stated, causal sequence hypotheses |
| History/geography | Events, timelines, places, sourced descriptions | Contextual facts, chronology, entity relations, source-sensitive beliefs |

These are candidate learning targets, not claims that text-only datasets provide direct sensory grounding or that a dataset's answer labels are always correct.

A single dataset may contribute to several target types. For example, a programming exercise may contain language constructions, mathematical constraints, procedural examples, and test cases. The importer must preserve these distinctions rather than flatten every row into a question-answer pair.

## 4. Dataset discovery and selection pipeline

Implement a small, provider-independent discovery interface. Hugging Face is the first adapter.

### 4.1 Discover metadata before data

The discovery stage should retrieve, where available:
- dataset repository ID and owner;
- description and dataset card;
- declared license and licence files;
- tags, language, task/domain metadata;
- configuration names and splits;
- file names, formats, sizes, and available Parquet exports;
- revision/commit identifier;
- dataset viewer validity and sample/column metadata;
- upstream citations, authorship, and known restrictions.

Use Hub metadata/search and Dataset Viewer endpoints before requesting data files. Do not download a whole repository merely to decide whether it is useful. Where possible, inspect a small preview and a bounded sample first.

### 4.2 Eligibility gates

A dataset is not eligible for automatic ingestion until it passes the applicable gates:

1. **Identity and provenance:** repository, owner, pinned revision, source URL, retrieval date, and file hashes can be recorded.
2. **Licence and terms:** licence is identified and compatible with the intended use. Unknown, absent, conflicting, or restrictive terms trigger manual review; do not silently interpret missing licence metadata as permission.
3. **Content scope:** the dataset is relevant to a declared learning objective.
4. **Format and schema:** columns, types, splits, encodings, and row structure can be interpreted.
5. **Quality sample:** duplicates, malformed rows, label consistency, language/domain mix, and obvious noise are assessed.
6. **Safety and privacy:** reject or quarantine material containing secrets, unnecessary personal data, malware, exploit payloads, or content outside the project's permitted scope.
7. **Evaluation integrity:** training examples are separated from validation and held-out tests; benchmark answer keys must not leak into learning input.
8. **Resource fit:** expected bytes, row count, processing cost, and maximum sample size fit the current job budget.

Eligibility is scoped to a specific dataset revision and intended use. A repository update creates a new reviewable revision; it does not silently replace a previously approved source.

### 4.3 Sampling before bulk acquisition

Default to metadata plus a small deterministic sample. Increase sample size only when the value and resource budget justify it. Prefer streaming, HTTP range access, or selected Parquet row groups where supported. Use bounded shards and persist the cursor so interrupted jobs resume safely.

Never assume that streaming means zero data transfer. Record bytes received and avoid repeated full scans.

## 5. Canonical dataset manifest

Every imported dataset revision must have a manifest stored with the learning job. Suggested fields:

- `source_type`: huggingface, human, ai_assisted, gaifia_experience, or other approved adapter;
- `source_id`: stable repository ID or human/AI lesson identifier;
- `source_url` and `source_owner`;
- `revision`: immutable upstream commit/revision where available;
- `retrieved_at`;
- `license`, `license_evidence`, `usage_decision`, and reviewer/status;
- `files[]`: path, format, byte size, SHA-256, and split;
- `schema`: column names, declared/inferred types, and parsing version;
- `domain_tags[]` and `intended_learning_targets[]`;
- `sampling_policy`, `sample_seed`, `row_cursor`, and byte budget;
- `quality_report`: duplicate rate, parse failures, missing fields, label checks, and known limitations;
- `contamination_policy`: benchmark/test overlap checks and excluded fields;
- `transform_version` and normalized-record hashes;
- `approval_status`, `rejection_reasons[]`, and audit references.

The manifest is an auditable record, not a claim that the underlying source is correct. Keep original source references and normalized data linked; do not discard provenance during transformation.

## 6. From rows to cognitive learning episodes

Do not make a dataset-specific importer directly mutate Gaifia's permanent knowledge. Use staged records:

`source row -> raw sample -> normalized example -> interpreted episode -> candidate learning targets -> validation -> accepted/rejected/deferred transaction`

Each normalized example should preserve:
- source row/file identity and hash;
- original fields or a recoverable source pointer;
- task/instruction, input, expected output/label where applicable;
- context, language, domain, and declared assumptions;
- whether the label is authoritative, heuristic, crowd-sourced, synthetic, or unknown;
- transformation and interpretation versions.

Then the shared learner may propose typed targets:
- declarative propositions/concepts/relations;
- lexical meanings and language constructions;
- procedures and algorithmic schemas;
- meta-procedures for strategy selection and revision;
- evaluation cases and counterexamples.

Dataset labels are evidence with provenance, not axioms. Contradictory labels remain visible as conflicts. A majority label or frequent pattern must not automatically become truth.

## 7. Prevent memorization, leakage, and false learning

Dataset ingestion is successful only when it leads to validated competence.

Required controls:
- split by source document, problem family, author, or other leakage-resistant grouping when appropriate—not merely random rows;
- keep held-out examples inaccessible to the learner during candidate formation;
- remove or flag exact and near duplicates across splits;
- detect benchmark answer keys, solutions, and test metadata accidentally included in training data;
- use counterexamples, near-miss cases, changed names, changed surface wording, and structurally novel tasks;
- compare against retrieval-only and fixed-template baselines;
- test transfer across at least one changed context or task family;
- report coverage and abstention as well as accuracy;
- record failed learning attempts and avoid counting ingestion volume as progress.

For programming datasets, code must never be executed merely because it appears in a repository. Treat code examples as untrusted input. Any later execution-based evaluation must use an isolated, resource-limited sandbox with no network, no secrets, restricted filesystem access, process/time/memory limits, and explicit test harnesses. The current architecture does not yet implement that sandbox.

## 8. Optional AI-assisted teaching

External models such as ChatGPT or Claude may be used as **optional teaching-material generators and reviewers**, not as Gaifia's inference engine or source of unquestioned truth.

Potential uses:
- propose a curriculum from a declared competence gap;
- create diverse examples and counterexamples;
- explain a concept in several ways;
- propose alternative decompositions or procedures;
- critique a candidate explanation or procedure;
- help identify missing assumptions and edge cases;
- generate evaluation cases that a separate evaluator then checks.

### 8.1 Separation of roles

Keep three roles distinct:
1. **Teacher/generator:** proposes candidate material.
2. **Verifier/evaluator:** checks correctness, consistency, provenance, and test quality; ideally uses formal checks, trusted references, independent methods, or human review rather than the same model merely agreeing with itself.
3. **Gaifia learner:** independently interprets the approved material, forms candidate knowledge/competence, and demonstrates transfer.

One model must not generate an answer and then be treated as an independent verifier of that same answer. Multiple model outputs are not automatically independent evidence.

### 8.2 Optional connection modes

- **Human-mediated mode (first):** an external assistant helps draft material; the user reviews it; approved structured material is committed to the repository or supplied to a learning job.
- **API mode (later, opt-in):** a GitHub Actions job may call a selected provider using a secret stored in GitHub Secrets. The key must never appear in source code, logs, artifacts, prompts, or committed files. Calls require an explicit provider, model, cost/token ceiling, request count, timeout, and data-sharing policy.
- **Offline mode:** use only already-approved local/repository datasets and Gaifia experience. No provider credentials or network access are needed.

No paid API may be enabled by default. No private user data, secrets, or private repository contents may be sent to an external teacher without explicit, scoped approval. AI-generated examples must be labelled as AI-generated and retain provider/model/version/prompt-template metadata where available.

### 8.3 Teacher feedback loop

A later teacher-assisted development loop may be:

`Gaifia attempt -> failure classification -> teacher suggestion -> candidate lesson/test -> independent verification -> Gaifia learning attempt -> held-out evaluation -> promotion or rejection`

Teacher feedback is a hypothesis about how to improve, not a command to modify Gaifia. The system must preserve the original failure, proposed intervention, evaluation outcome, and any regressions.

## 9. Source-independent interfaces

Keep provider-specific code behind narrow adapters:

- `DatasetCatalog.search(query, filters, budget)`
- `DatasetCatalog.inspect(source_id, revision)`
- `DatasetReader.sample(source_id, revision, split, cursor, limit, byte_budget)`
- `DatasetPolicy.evaluate(manifest, intended_use)`
- `DatasetNormalizer.normalize(raw_record, schema_version)`
- `LearningQueue.submit(manifest_id, normalized_batch)`
- `TeacherProvider.propose(request, budget)` — optional and disabled by default
- `CandidateVerifier.evaluate(candidate, evidence, held_out_suite)`
- `ProvenanceStore.record(source, transformation, decision)`

The core learner receives normalized, provenance-linked episodes. It does not need to know whether a row originated on Hugging Face, from a human lesson, or from an optional teacher.

## 10. Resource and bandwidth policy

For the first implementation:
- metadata-first discovery;
- sample before bulk download;
- stream supported sources and process bounded batches;
- pin revisions and cache verified immutable shards;
- use checksums to avoid unnecessary re-downloads;
- store large source archives in object storage only when permitted and justified;
- keep compact normalized learning records separate from raw source files;
- make maximum bytes, rows, wall time, memory, and API spend explicit job parameters;
- checkpoint cursor and accepted transaction after every shard;
- allow the user to inspect the proposed dataset and its expected transfer size before a large import.

Do not mirror entire Hugging Face repositories by default. Do not store a duplicate of material that can be reproducibly referenced and lawfully streamed, unless offline availability, reproducibility, or licence terms justify a retained copy.

## 11. Implementation sequence

### S0 — Contract and manifest
Define manifest schema, source IDs, revision pinning, provenance records, licence states, and normalized-example schema. No bulk ingestion.

### S1 — Hugging Face discovery adapter
Search public dataset metadata, inspect cards/configurations/splits/files, query Dataset Viewer metadata, and return a ranked shortlist with licence/resource warnings. No automatic learning.

### S2 — Bounded preview and sample
Retrieve a small deterministic sample, record bytes and hashes, parse supported text/tabular formats, and produce a quality report.

### S3 — Human-reviewed curriculum import
Convert approved examples into normalized episodes with source provenance. Keep evaluation data isolated.

### S4 — Learning integration
Feed normalized episodes to the existing shared learning lifecycle. Measure held-out transfer, not ingestion count.

### S5 — Optional teacher adapter
Only after the offline pipeline works: provider interface, secrets handling, explicit opt-in, budget limits, privacy controls, generated-data labels, independent verification.

### S6 — Adaptive source selection
Later, Gaifia may identify a competence gap and recommend a dataset or lesson. It must not autonomously accept licence terms, access gated/private data, spend money, or transmit private information.

## 12. Required evaluation

Add the following tests to the project test registry:

- **T63 — Dataset manifest and provenance integrity:** pinned revision, source row, transformations, and hashes remain traceable end to end.
- **T64 — Licence/eligibility fail-closed behavior:** missing or incompatible licence evidence prevents automatic ingestion.
- **T65 — Metadata-first bounded discovery:** shortlist generation does not download dataset payloads and respects request/byte budgets.
- **T66 — Streaming and resume:** bounded samples resume from a durable cursor without duplicate normalized records.
- **T67 — Schema and quality assessment:** malformed, duplicated, inconsistent, and missing-field examples are detected and reported.
- **T68 — Split and benchmark leakage resistance:** held-out examples and answer keys do not enter candidate learning.
- **T69 — Learning versus memorization:** compare learned competence with retrieval-only and fixed-template baselines on unseen tasks.
- **T70 — Cross-domain transfer:** test whether a learned relation or procedure transfers to a distinct surface form or task family.
- **T71 — Teacher/verifier independence:** generated material cannot self-approve; provenance and independent checks are required.
- **T72 — Optional provider isolation:** disabling or removing teacher credentials leaves core learning and inference operational.
- **T73 — API cost, privacy, and secret controls:** provider calls enforce opt-in, cost/request limits, and no secret leakage.
- **T74 — Untrusted code/data handling:** malicious or executable dataset content cannot run in the importer or learner.
- **T75 — Low-bandwidth acquisition:** report bytes transferred, cache reuse, processing throughput, and learning value per byte.

All tests are planned. No dataset has been selected, imported, or evaluated by Gaifia; no AI-assisted API has been connected; no learning result exists.

## 13. Open questions before implementation

- Which data formats should be supported in the first importer: JSONL/JSON and CSV first, with Parquet after measuring dependency and memory costs?
- Which licence categories are acceptable for local learning, redistribution of normalized examples, and public release? These are separate questions and require explicit policy.
- How should multilingual text be represented when the initial language front end is English-first?
- How can dataset-specific benchmark leakage be detected beyond exact duplicate matching?
- Which sources offer the strongest small, high-quality examples for each first competence gate?
- Should raw data be retained, or only pinned source references, hashes, and approved normalized records?
- Which external teacher provider, if any, is acceptable after cost, privacy, quality, and independent-verification evaluation?

## 14. Current status

This document defines the research and integration plan. It does not mean a Hugging Face connector, importer, AI teacher, dataset, or training pipeline has been implemented. The first practical step after architecture approval is a metadata-only Hugging Face discovery prototype, followed by a tiny, manually reviewed sample—not a large download or bulk training run.
