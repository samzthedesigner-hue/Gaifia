# Gaifia provider expansion implementation

**Scope:** Gaifia's dataset acquisition and language-learning front end only. No Chromium application source, repository, package, manifest, or workflow is modified by this work.

## Implemented in this slice

- `gaifia.dataset_provider_registry` catalogs cross-domain learning sources and modalities, including Hugging Face, GitHub, GitLab, Software Heritage, Bitbucket, Codeberg, SourceHut, Wikidata, WordNet, Wikipedia, OpenStax, PMC, arXiv, OpenAlex, Project Gutenberg, Common Voice, LibriSpeech, VoxPopuli, Clotho, AudioSet, VATEX, WebVid, World Bank, NASA and NOAA.
- Hugging Face dataset search now returns bounded metadata candidates (ID, immutable revision when available, licence, tags, gated/private flags and downloads). Existing revision-pinned Dataset Viewer streaming remains the only implemented HF row-stream path.
- GitHub, GitLab and Codeberg adapters support bounded repository/project discovery, immutable commit pinning, and selected-file retrieval. GitHub handles truncated recursive trees with a bounded directory fallback; GitLab file listing uses bounded pagination. Software Heritage supports origin discovery, visit-to-snapshot-to-revision-to-directory resolution, directory listing and content-SWHID retrieval.
- Retrieved code files can be converted into `code_source_v1` rows and passed through the same G77 provenance/licence/review/deduplication/byte-budget intake as HF rows. Only explicitly approved licences are accepted; paths, file size, UTF-8 content, content digest and credential-like secrets are checked. No source code is executed.
- G77 recognizes a `code_artifact` record carrying provider, repository, immutable revision, licence, path, language, source and SHA-256. This preserves source material; it is not yet a code-mastery learner. Codeberg was added as an implemented public source alongside GitHub, GitLab and Software Heritage.
- The HF discovery catalogue now contains search seeds across language, facts, dialogue, stories, poetry, programming, mathematics, logic, science, audio/speech, video, vision/OCR, geography/history and scientific data. `search_huggingface_domain` routes domain searches across a bounded term set and deduplicates results. These are discovery candidates, not licence approvals or training-ready claims.
- G90 adds Hugging Face audio/video row adapters that preserve immutable media asset references and require source-provided transcript/frame/speech timestamps. Transcript-only audio records and video records without frame assets are rejected.
- G91 adds HF row adapters for general documents, narratives/stories, poetry and explicitly speaker-labelled conversations. These source-specific formats route through `prepare_provider_batch` and G77; stable source-family IDs are mandatory, and speaker identities/annotations are never invented.
- G92 adds bounded Wikidata entity search/fetch and reference-preserving fact assertion conversion, plus Wikipedia article search and revision-pinned text extraction. These rows can enter the provider-neutral typed batch and the same D0-D5 developmental gate boundary after explicit source review.
- G93 adds MBPP and HumanEval-style programming-task adapters that preserve prompts, reference solutions and source-provided tests, plus a generic algorithmic-task adapter for explicit algorithm/complexity/test annotations. HumanEval-style benchmark records must remain sealed evaluation data, not training material.
- The English front end now has an extensible bounded `LanguageLexicon`, a larger relation/action inventory, multiword relation patterns, inflected relation forms, and lexical-verb yes/no questions. Reviewed language-construction training can induce relation patterns from training-only groups, validate them on held-out groups, persist the approved lexicon and reload it into the on-device discourse/runtime path.

## Provider implementation boundary

| Provider family | Current implementation |
|---|---|
| Hugging Face | Metadata search, revision inspection, bounded resumable row streaming; only registered source adapters can normalize rows |
| GitHub | Repository search, licence review, immutable commit pinning, bounded tree listing with truncated-tree directory fallback, selected-file fetch |
| GitLab | Public project search, licence review, immutable commit pinning, paginated repository-tree listing and selected-file fetch; no token required for public projects |
| Codeberg | Public repository search, explicitly reviewed licence pinning, immutable commit pinning, tree listing and selected-file fetch |
| Software Heritage | Origin search, visit/snapshot/revision/directory resolution, directory listing and content-SWHID fetch; automated original-licence resolution remains outstanding |
| Bitbucket, SourceHut | Catalogued discovery targets; provider-specific API adapters remain outstanding |
| Wikidata | Entity search/fetch and reference-preserving fact assertion normalization; CC0 review still required |
| Wikipedia | Article search and revision-pinned text extraction; CC-BY-SA review still required |
| WordNet, OpenStax, PMC, arXiv, OpenAlex, Gutenberg, World Bank, NASA, NOAA | Catalogued domain sources; dedicated fetch/normalization adapters remain outstanding |
| Common Voice, LibriSpeech, VoxPopuli, Clotho, AudioSet, VATEX, WebVid | Catalogued audio/video sources; release-specific media fetchers, licence/consent review, modality-aligned manifests and actual audio/video learners remain outstanding |

## Critical remaining work

1. Add provider-specific metadata, revision and bounded content adapters for the catalogued non-HF knowledge/science/literature/audio/video sources.
2. Add source-family-aware licence resolution for each code file, including repository history and SWH origin provenance. Never infer permission from public access.
3. Build robust programming curriculum adapters beyond the new prompt/solution/test records and static Python AST-shape statistics: multi-language parsing, algorithm/problem decomposition, specification interpretation, test reasoning, debugging, refactoring, architecture, dependency/API use, and isolated execution-based evaluation. Execution must be sandboxed; the current source adapters do not run code.
4. Build actual learners and held-out evaluations for language, code, factual/knowledge graph, dialogue, narrative/poetry, science, audio and video. Dataset availability and schema acceptance do not equal learned competence.
5. Expand English grammar beyond the newly learned subject–relation–object construction patterns through data-backed lexical/construction acquisition: determiners, number, tense/aspect, modality, quantification, argument roles, passives, coordination, subordination, discourse, reference, pragmatics, paraphrase and ambiguity. The current front end remains a conservative constructional slice and must abstain outside its measured coverage.
6. Connect all reviewed providers to the G83-to-G67 developmental runner only after the matching domain learners and D0-D5 stage callbacks are real and independently evaluated.

## Training-readiness statement

No broad-domain training run is claimed by this implementation. The first real run must be launched only after the provider, dataset revision, licence review, learner, split manifest, stage runners, checkpoint/resume path and resource profile are all present. A successful metadata search or accepted record count is not a training success.


## Verification

The complete qualification workflow passed on implementation commit
`7cec52bf080104f043977c9023778d472a2ce9b0`: root/Android Python mirror
integrity, full Python regression, Android lifecycle unit tests, arm64 APK
build, package/ABI verification and checksum. The sealed-HumanEval intake
guard and its tests were added immediately afterward; they are awaiting the
next complete workflow run.


## Expansion pass — 2027-01-02

- Hugging Face domain discovery now covers additional fields beyond the initial catalogue: linguistics, multilingual corpora, translation, education, psychology, sociology, law, politics, finance, business, agriculture, environment, engineering, robotics, cybersecurity, statistics, materials science, energy, arts, music theory, accessibility, cooking, games, sports, transportation, architecture, philosophy, mythology/folklore, design and geospatial learning. Discovery fans out over bounded search terms and deduplicates dataset IDs. Search results remain candidates only; each exact dataset still needs revision, licence, privacy, provenance, schema and split review.
- The provider catalogue now additionally recognises Zenodo, Internet Archive, Open Library, Common Crawl, Europeana, OpenAIRE, Kaggle and OpenML. Their entries are intentionally marked manual-review or catalogue-only until their provider-specific access, rights and normalization adapters are implemented. This is not a claim that every catalogue provider can already stream training rows.
- The provider registry continues to distinguish a provider's domain coverage from implemented row access and from a real learner. The existing implemented code-source paths are GitHub, GitLab, Codeberg and Software Heritage; Bitbucket and SourceHut remain catalogue-only. The new pass did not touch the Chromium Android app or its repository, package, manifest, source or workflow.
- `language_frontend.py` now exposes bounded English surface-construction evidence for determiners, pronouns, quantifiers, modal auxiliaries, tense candidates, progressive/perfect aspect candidates, passive-voice candidates, coordination, subordination, prepositions, negation, number words and common contractions. This supplements rather than replaces the conservative intent parser; surface markers are not treated as a complete parse. It is not yet full English competence. Remaining language work includes clause/argument structure, agreement, tense/aspect composition, modality scope, quantification, reference/coreference, relative and complement clauses, discourse/pragmatics, idioms, ambiguity, dialect/register variation and broad held-out coverage.
- New root tests and byte-identical Android Python/assets mirrors cover the expanded HF domain map, added provider catalogue entries and English construction-feature extraction. CI qualification is pending for this expansion pass.



## Expansion pass — typed general-domain adapters

- Fixed a critical query-map issue: every Hugging Face domain now has a tuple of full search terms. A regression test verifies no domain value is accidentally iterated character-by-character, and that every registered provider domain has an HF discovery route.
- Added conservative adapters for paired translation records, lexical entries with source-provided senses, knowledge-graph relations, research abstracts, schema-bound tabular observations, instruction/output pairs, code-review records and software-debugging records with source-provided tests and fixes.
- Added matching fail-closed G77 task contracts. Adapters preserve stable experience IDs, source-family IDs, immutable HF dataset revision/config/split locators and source-provided targets. They do not invent translations, facts, findings, fixes or annotations.
- Root, Android Python and Android assets copies are mirrored, with regression tests in root and both Android test trees.
- CI run 1077 was an older in-flight merge ref and failed mirror integrity because it predated the new adapter files. New runs were triggered for the latest mirrored commits; final qualification remains pending.


## Universal dataset workspace and CodeVault import bridge — 2027-01-02

- Added `gaifia.dataset_workspace` with one intake contract for pasted or locally imported plain text, Markdown, JSON, JSONL/NDJSON, CSV and TSV. Typed JSON records are preserved, including programming, factual, dialogue, literary and multimodal task records. Plain text/Markdown are split into bounded document records; CSV/TSV retain their columns and values for later schema mapping/review.
- Intake is bounded by bytes, row count and row size; stable row identities and source-family identifiers are added without inventing semantic labels. Recognized task types are checked against the existing strict curriculum contracts. Invalid rows are reported rather than silently treated as learning.
- The Android Datasets workspace now accepts pasted content directly (it no longer requires a file selection), offers JSON/JSONL/CSV/TSV/text/Markdown formats, and sends all formats through the same universal typed intake before existing governance and staging.
- Added a read-only `CodeVaultReadOnlyClient` contract for paginated dataset retrieval from a CodeVault HTTPS API backed by its Neon primary database and D1 synchronized read model. It keeps DB credentials on the CodeVault server, accepts bounded cursor pages, and maps source files to inert code-artifact records with original provider/repository/revision/licence/path/language and content hashes. Imported code is not executed.
- CodeVault's exact read API route and response schema have not yet been exposed in the Gaifia repository, so the bridge is implemented as a strict client contract but is not yet connected to a live CodeVault endpoint. It must not guess SQL table names or use the CodeVault database password inside Gaifia. The live connection requires the corresponding read-only endpoint to be confirmed/implemented on the CodeVault service.
- This workspace expands ingestion/staging, not learner coverage: many task types can now be preserved and governed, but the current phone training runner still has registered learners for only a subset. Dataset intake must not be reported as learned competence.


## CodeVault source parity expansion — 2027-01-02

The Gaifia registry now includes every code-source family previously used or planned in CodeVault:

- GitHub, GitLab, Hugging Face datasets/models, Codeberg and Software Heritage.
- SourceForge and F-Droid.
- CodeVault's own governed source-code records.

The existing revision-pinned file adapters cover GitHub, GitLab, Codeberg and Software Heritage. Hugging Face code datasets use the existing Hub metadata discovery and immutable-revision dataset-server streaming route. The new `code_dataset_catalog.py` adds discovery seeds for The Stack v2, StarCoderData, CodeSearchNet, MBPP, HumanEval, CodeContests, CodeAlpaca, CommitPack and other software task families. These are discovery hints, not claims that every named dataset is currently available, licensed, or approved. Each must resolve against the live Hub and pass exact revision, licence, split, provenance and task checks.

SourceForge now has a bounded metadata adapter for public project and Git-mount metadata. F-Droid has a bounded parser for already obtained signed index-v1 metadata, extracting upstream source URLs and declared licence/version information only; it never treats APK binaries as training examples. These two sources are explicitly marked `metadata_only`: Gaifia does not yet retrieve source files from SourceForge or automatically resolve F-Droid source URLs into verified forge pins. Their presence in the registry is not represented as full source ingestion.

Other CodeVault providers and adjacent domains are retained in the cross-domain registry. No provider's public availability implies a training licence. The CodeVault bridge remains a client contract pending the live read-only CodeVault API endpoint and authentication contract.


## Live CodeVault API contract integration — 2027-01-02

The CodeVault repository was inspected and its deployed Worker contract is now reflected in Gaifia's client. The exact public read-only API base is `https://codevault-edge.samzthedesigner.workers.dev/api/public/v1`.

- Gaifia reads `GET /source-files?limit=&offset=&q=&platform=&language=`, then retrieves each indexed file through `GET /source-files/{id}/content` from Neon.
- It can separately request `GET /mirror/source-files/{id}/content` from the Cloudflare D1 mirror. D1 responses that are explicitly truncated are not accepted as complete source files.
- The client follows the documented unauthenticated read-only contract and does not forward bearer tokens, device keys, Neon credentials, SQL, or write requests.
- The CodeVault API deliberately exposes only public indexed source files from GitHub, GitLab, Codeberg and Software Heritage. It does not expose private records, saved snippets, or personal/device data. The client therefore imports only this public source-file scope.
- The current public API metadata does not provide a verified upstream licence or commit revision. Imported rows are consequently stored as `code_artifact_candidate` with `review_status=pending`, content SHA-256 and original CodeVault source reference. They are not promoted to training-ready `code_artifact` records and cannot bypass rights/revision review.
- Page size is capped at ten full-content reads per request; individual source files are capped at 250 KB in Gaifia. Cursor pagination is the API's numeric offset. The CodeVault API's own response metadata remains the authority for pagination.

This is now a concrete client for the actual CodeVault Worker API rather than the earlier hypothetical endpoint contract. Live endpoint availability and end-to-end Android execution still require qualification.


## CodeVault database source integration — 2027-01-02

- Added `gaifia.codevault_read_api`, using the supplied Cloudflare Worker base URL and its documented GET-only routes. It lists public source-file metadata with bounded pagination, retrieves complete primary Neon content, and can separately inspect the D1 mirror preview.
- The adapter supports every code-source platform exposed by CodeVault's public API: GitHub, GitLab, Codeberg and Software Heritage. It preserves platform, repository, path, language, stable CodeVault file ID, source URLs and content digest. The separate Hugging Face code-dataset stream remains enabled through the HF dataset provider; CodeVault's README explicitly excludes HF Datasets from its source-file database API.
- Imported records enter G77 as `code_artifact_candidate` with `review_status=pending`. CodeVault's documented content response does not guarantee a reviewed immutable revision or SPDX licence, so the connector never invents either or promotes a file to `code_artifact`. Complete Neon records are the canonical full-content source. D1 mirror responses may be imported as explicitly marked review previews, including truncated previews, but they always carry `training_eligible=false` and are blocked from learner intake.
- The connector is HTTPS-host-pinned, GET-only, bounded by page/response/content limits, validates IDs, platform, path, UTF-8 encoding, content byte counts and SHA-256 where the API returns a SHA-256 digest. No CodeVault credentials or database credentials are stored in Gaifia.
- The native training screen's existing Neon and D1 import actions now use this strict adapter and save candidates into the review-only inbox with resumable numeric-offset cursors. Changing the search query resets the cursor; completed imports no longer restart at page zero.
- The CodeVault API integration is implemented and mock-tested by contract. Live endpoint pagination/content reads and the full root/Android qualification workflow still need to be run in the target environment.
