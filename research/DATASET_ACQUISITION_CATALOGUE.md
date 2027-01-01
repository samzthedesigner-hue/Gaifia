# Gaifia external dataset acquisition catalogue

**Status:** Initial source catalogue; no dataset is automatically approved for learning by being listed here.  
**Purpose:** discover, inspect and acquire small, provenance-preserving slices for Gaifia's non-neural, CPU-first learning system.  
**Last reviewed:** 2026-12-31.

## Acquisition rule

Do not download entire corpora by default. Discover metadata, pin a source revision, inspect its licence and terms, inspect a bounded sample, record hashes and provenance, then stream a size-limited slice. Imported text is only *experience material*: it must be interpreted, structured, tested against counterexamples and held-out examples, and consolidated before it counts as learned competence.

The existing G25/G33 path requires metadata eligibility, a fingerprinted JSONL stream, strict row schema, safety review, deduplication and bounded intake. The current G27/G30 trainer does **not** yet consume arbitrary natural-language, science, code or knowledge-graph datasets. Do not feed raw provider rows directly into the arithmetic-only first pilot.

## Initial catalogue by learning domain

| Domain | Source | Useful contribution | Licence / restriction | Initial decision |
|---|---|---|---|---|
| Mathematics | [GSM8K](https://huggingface.co/datasets/openai/gsm8k) | Multi-step arithmetic word problems; natural-language problem decomposition | MIT declared on Hub | Metadata/sample review; keep official test split sealed |
| Mathematics | [OpenMathInstruct-1](https://huggingface.co/datasets/nvidia/OpenMathInstruct-1) | Large problem/solution corpus; generated solutions need independent verification | Verify exact card/revision and upstream GSM8K/MATH terms before use | Hold; too large for phone-first initial batches |
| Programming | [MBPP](https://huggingface.co/datasets/Muennighoff/mbpp) | Small Python tasks with solutions and executable tests | CC-BY-4.0 declared on Hub | High-priority bounded sample; preserve attribution and test provenance |
| Programming | [The Stack v2](https://huggingface.co/datasets/bigcode/the-stack-v2) | Repository/code metadata across hundreds of languages; Software Heritage identifiers | Not a blanket licence; underlying repository licences govern each file | Metadata discovery only; retrieve content only after per-repository/per-file licence and policy checks |
| Programming | [Software Heritage](https://www.softwareheritage.org/) | Durable source-code archive and provenance identifiers | Original repository/file licence applies | Per-file selection only; no indiscriminate bulk mirroring |
| Language | [English Wikipedia text](https://huggingface.co/datasets/ffatty/plaintext-wikipedia-full-english) | Encyclopedic vocabulary, definitions, entity descriptions and expository language | CC-BY-SA-4.0 declared; attribution/share-alike obligations | Small sampled slices only; exclude from redistribution unless obligations are met |
| Language / lexical semantics | [WordNet](https://wordnet.princeton.edu/) | Synsets, lexical relations, hypernymy, meronymy and word senses | Princeton WordNet licence; retain required notices | High-priority structured lexical resource after licence notice review |
| Knowledge graph | [Wikidata](https://www.wikidata.org/) | Entity identifiers and typed relations; useful for grounded fact/relation examples | Structured data CC0; media may have separate licences | High-priority relation-only extraction; avoid media assets |
| Commonsense / event reasoning | [Cosmos QA](https://huggingface.co/datasets/allenai/cosmos_qa) | Narrative context, likely causes/effects and implicit commonsense questions | CC-BY-4.0 declared on Hub | High-priority small sample; labels are hypotheses to test, not unquestionable truth |
| Science | [SciQ](https://huggingface.co/datasets/allenai/sciq) | Physics, chemistry and biology questions with supporting evidence passages | CC-BY-NC-3.0 declared; non-commercial restriction | Hold until intended-use compatibility is confirmed; never treat as unrestricted |
| Science / textbooks | [OpenStax](https://openstax.org/) | Structured, reviewed introductory textbooks across biology, chemistry, physics and mathematics | Generally CC-BY-4.0, with book-specific exceptions/attributions | High-priority source; inspect each book's front-matter licence and third-party figures |
| Science / research | [PubMed Central Open Access Subset](https://pmc.ncbi.nlm.nih.gov/tools/openftlist/) | Full-text biomedical research articles and structured scientific explanations | Article-specific licence; OA status alone is not a licence | Select only explicitly compatible article licences; keep citations and article IDs |
| Science / research | [arXiv](https://arxiv.org/) | Physics, mathematics, computer science and related papers | Per-paper licence; submission does not imply unrestricted reuse | Abstract/metadata discovery first; full text only after licence inspection |
| History / geography / economics | [World Bank Open Data](https://data.worldbank.org/) | Indicators, time series, definitions and country-level comparisons | Check dataset-specific terms; World Bank datasets commonly use CC-BY-4.0 | High-priority tabular data with source/version metadata |
| Earth / climate | [NASA Open Data](https://data.nasa.gov/) and [NOAA](https://www.noaa.gov/information-technology/open-data-dissemination) | Earth observation, weather, climate and physical-science observations | Usually public access, but check product-specific third-party restrictions and attribution | Metadata and compact tabular products first |
| Human narratives / public-domain literature | [Project Gutenberg](https://www.gutenberg.org/) | Long-form language, narrative events and discourse examples | US public-domain status and Project Gutenberg trademark/terms require jurisdiction-specific review | Select only works whose rights status is verified for the intended use |

## Other source adapters

- **GitHub:** discover repositories by topic/language, pin immutable commits, enumerate source paths, and retrieve selected files. A truncated recursive tree triggers a bounded directory traversal fallback. Inspect the actual licence file and file-level provenance. Exclude secrets, credentials, personal data, malware, generated/vendor blobs, and files with unclear rights. GitHub public visibility is not permission to ignore the repository licence.
- **GitLab:** public project discovery, immutable commit pinning, paginated repository-tree listing and selected-file fetch; no access token is required for public repositories.
- **Codeberg:** public Forgejo-compatible repository discovery, explicitly reviewed licence pinning, immutable commit pinning, tree listing and selected-file fetch.
- **Software Heritage:** search archived origins, resolve completed visits through snapshots/revisions/directories, list directory entries and retrieve content by SWHID. Original source licences still require separate review.
- **CodeVault:** connect only through an explicitly authorised, read-only export/API. Preserve database/table/record identifiers and original licences. Do not infer that all records are redistributable or training-eligible.
- **Hugging Face:** use Hub search and dataset cards for discovery; use Dataset Viewer/Parquet metadata and streaming/range access for bounded sampling. A Hub listing is not a quality, safety or licence guarantee.
- **Other public data portals:** add providers through adapters that return the same provenance envelope; never bake provider-specific assumptions into the cognitive learner.

## Required provenance envelope

For every selected dataset revision and every imported record retain:
- provider, owner, canonical source URL, dataset/repository ID;
- immutable revision/commit where available, retrieval timestamp and file path;
- declared licence, licence evidence URL, terms review and intended-use decision;
- upstream citations and original record/document/repository identifier;
- file SHA-256, byte count, format, split and schema version;
- sampling seed, row cursor, byte/record budget and transformation version;
- quality report, duplicate decision, privacy/safety review and reviewer status;
- train/validation/test assignment and group key to prevent leakage.

## Priority acquisition order

1. **Small structured foundations:** WordNet, Wikidata relation slices, GSM8K train-only sample and MBPP train-only sample.
2. **Narrative and causal material:** Cosmos QA train-only sample plus carefully selected public-domain/appropriately licensed narratives.
3. **Science:** OpenStax text sections and selected compatible PMC articles; SciQ only if non-commercial restrictions are acceptable.
4. **Programming breadth:** licensed small repositories and selected The Stack v2/SWH identifiers after per-file licence verification.
5. **Tabular real-world knowledge:** World Bank, NASA and NOAA compact datasets.
6. **Scale only after the learner adapters exist:** larger corpora such as OpenMathInstruct and broad code collections.

## Explicit exclusions and safeguards

- No pretrained model weights or external LLM outputs as a substitute for Gaifia's own learning.
- No unrestricted scraping of websites, private repositories or user databases.
- No dataset with unknown, missing, conflicting or incompatible terms is automatically ingested.
- No benchmark validation/test answers enter training.
- No raw source corpus is copied into the Git repository. Training data belongs in a separately managed local dataset store on the phone; the repo stores manifests, adapters, hashes and compact fixtures only.
- No claim that the current arithmetic-only G27/G30 runner has learned these domains. Domain-specific interpreters/adapters and evaluation gates must be implemented first.

## Official streaming and catalogue documentation

- [Hugging Face dataset catalogue](https://huggingface.co/datasets)
- [Hugging Face dataset overview](https://huggingface.co/docs/hub/en/datasets-overview)
- [Hugging Face streaming datasets](https://huggingface.co/docs/hub/en/datasets-streaming)
- [Hugging Face Datasets library](https://huggingface.co/docs/datasets/index)

Streaming avoids downloading an entire dataset in advance, but bytes actually read still consume bandwidth and storage/cache. Keep explicit per-provider and per-run budgets.


## Expanded provider implementation — 2027-01-01

The executable provider registry and current adapter boundaries are documented in
`research/PROVIDER_EXPANSION_IMPLEMENTATION.md`.

- Hugging Face now has bounded cross-domain dataset metadata search in addition to immutable-revision inspection and resumable row streaming. Dataset discovery seeds are recorded in `curriculum/dataset_catalogue.json` for language, facts, conversations, stories, poetry, programming, mathematics, logic, science, audio/speech, video, vision/OCR, geography/history and scientific data. Every candidate still requires a fresh metadata, licence, schema and sample review.
- GitHub and GitLab now have bounded repository/project search, immutable commit pinning, and selected source-file retrieval. Software Heritage has origin discovery and content-SWHID retrieval. Pinned code records pass through G77's common review, licence, provenance, privacy, duplicate and byte-budget gates.
- Bitbucket, Codeberg and SourceHut are represented in the provider registry as future code-source adapters, not falsely marked as implemented.
- Wikidata, WordNet, Wikipedia, OpenStax, PMC, arXiv, OpenAlex, Project Gutenberg, World Bank, NASA and NOAA are catalogued for knowledge, language, literature, science and structured facts. Their provider-specific acquisition adapters remain outstanding.
- Common Voice, LibriSpeech, VoxPopuli, Clotho, AudioSet, VATEX and WebVid are catalogued for modality-aligned audio/video learning. Release-specific asset retrieval, rights/consent checks, speaker/video-family splits and real audio/video learners remain outstanding.

**Important:** provider breadth, dataset rows, transcripts and source files are not proof of mastery. Code artifacts are preserved but never executed by the importer. The existing MBPP adapter remains static Python AST analysis only; exceptional coding ability requires real multi-language learners, algorithmic and software-engineering curriculum, sandboxed execution tests, debugging/repair loops and held-out transfer evaluation. The language front end has a larger extensible lexical/construction inventory but is still not a general-English parser.


### Additional non-HF knowledge and text providers

- **Wikidata:** bounded entity search and revision-hashed entity fetch. Only referenced statements become fact-assertion rows; statement IDs, qualifiers and source-reference metadata are preserved. CC0 licence review is still required.
- **Wikipedia:** bounded article search and revision-pinned plaintext extraction. The original page revision ID is retained and CC-BY-SA attribution/share-alike review is required.
- Both can be passed through `prepare_external_typed_batch`, which binds the exact snapshot revision and licence review before G77 intake. The same provider-neutral D0-D5 entry point is available; it still requires actual domain learners and stage runners.

### HF text and modality-specific row adapters

- `hf_document_text`, `hf_narrative_text`, `hf_poetry_text`, and `hf_conversation_text` adapt source rows into typed G77 records. Conversations require explicit speaker labels; stories and poems retain source text without fabricated literary annotations.
- `hf_audio_aligned` requires an immutable audio asset reference, language, transcript and source-provided timestamped segments.
- `hf_video_aligned` requires an immutable video asset reference and timestamped frame assets; optional speech segments retain their original timestamps.
- These adapters preserve HF dataset revision/config/split references. They do not yet download/stream the referenced media bytes into an audio/video learner. Actual modality fetchers, perception learners and held-out evaluation remain open.
