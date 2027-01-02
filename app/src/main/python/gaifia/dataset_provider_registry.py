"""G88: cross-domain provider registry for Gaifia's learning-source layer.

This is a discovery/routing catalogue, not an approval list. A provider entry
states what it can host or expose; each dataset/repository/file still requires
revision pinning, rights review, provenance, bounded sampling and task-specific
validation before intake. No provider is trusted by default.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .core import GaifiaError


@dataclass(frozen=True, slots=True)
class ProviderSpec:
    provider_id: str
    domains: tuple[str, ...]
    modalities: tuple[str, ...]
    source_kinds: tuple[str, ...]
    adapter_status: str
    discovery_home: str
    notes: str

    def __post_init__(self) -> None:
        if not self.provider_id or not self.domains or not self.source_kinds:
            raise GaifiaError("provider spec requires identity, domains and source kinds")
        if self.adapter_status not in {"implemented", "metadata_only", "catalogue_only", "manual_review"}:
            raise GaifiaError("unknown provider adapter status")


# Domains are deliberately broad. The learner target and record schema are
# selected per dataset; a provider's presence does not imply learner coverage.
_PROVIDER_ROWS = (
    ("huggingface", ("language","facts","conversation","stories","poetry","programming","mathematics","logic","science","history","geography","audio","speech","music","video","vision","documents","linguistics","multilingual","translation","education","psychology","sociology","law","politics","finance","business","agriculture","environment","engineering","robotics","cybersecurity","statistics","materials_science","energy","arts","music_theory","accessibility","cooking","games","sports","transportation","architecture","philosophy","religion_mythology","design","geospatial"), ("text","code","audio","video","image","tabular"), ("dataset","model_card_metadata"), "implemented", "https://huggingface.co/datasets", "Primary cross-domain dataset catalogue; use immutable Hub revisions and bounded Dataset Viewer/streaming access. Never import model weights."),
    ("github", ("programming","software_engineering","documentation","tests","algorithms"), ("code","text"), ("repository","file","release_metadata"), "implemented", "https://github.com", "Repository and file discovery; public visibility is not a licence. Review repository and file provenance; exclude secrets, generated/vendor blobs and unsafe payloads."),
    ("gitlab", ("programming","software_engineering","documentation","tests","algorithms"), ("code","text"), ("project","repository","file"), "implemented", "https://gitlab.com", "Use public API or explicitly authorised token; inspect project licence and individual file provenance."),
    ("software_heritage", ("programming","software_history","repository_provenance"), ("code","metadata"), ("origin","snapshot","revision","directory","content"), "implemented", "https://www.softwareheritage.org", "Resolve SWHIDs to immutable origin/snapshot/content; preserve original repository licence and origin."),

    ("codevault", ("programming","software_engineering","documentation","tests","algorithms"), ("code","text","metadata"), ("public_source_file","repository_metadata","source_blob"), "implemented", "https://codevault-edge.samzthedesigner.workers.dev/api/public/v1", "Read-only integration to CodeVault public indexed source files through Neon primary and D1 mirror APIs. Only public source-file records from GitHub, GitLab, Codeberg and Software Heritage are exposed; imported records remain pending licence/revision review."),
    ("sourceforge", ("programming","software_engineering","documentation","tests"), ("code","text","metadata"), ("project","git_repository","revision_metadata"), "metadata_only", "https://sourceforge.net", "SourceForge Allura REST can discover project and Git mount metadata. Source file retrieval is not yet implemented; clone URLs and project-level licence labels require further per-repository review."),
    ("fdroid", ("programming","android","mobile_development","software_engineering"), ("code","metadata","text"), ("package","source_repository","release_metadata"), "metadata_only", "https://f-droid.org", "F-Droid signed index metadata exposes package source URLs and licences. Verify signed index, source revision and upstream licence; APKs are not training source."),
    ("huggingface_code_datasets", ("programming","software_engineering","algorithms","code_search","code_generation","debugging"), ("code","text","structured"), ("dataset","code_pair","problem_solution","repository_sample"), "implemented", "https://huggingface.co/datasets", "Use the Hugging Face dataset-server revision-pinned streaming adapter; dataset candidates still require exact revision, licence, split and task validation."),
    ("bitbucket", ("programming","software_engineering","documentation"), ("code","text"), ("repository","file"), "catalogue_only", "https://bitbucket.org", "Repository discovery only until API and licence adapter is implemented."),
    ("codeberg", ("programming","software_engineering","documentation"), ("code","text"), ("repository","file"), "implemented", "https://codeberg.org", "Forgejo-compatible source; inspect repository licence and file history."),
    ("sourcehut", ("programming","software_engineering","documentation"), ("code","text"), ("repository","file"), "catalogue_only", "https://sr.ht", "Repository discovery only; per-project terms and source provenance required."),
    ("wikidata", ("facts","knowledge_graph","history","geography","science"), ("structured","tabular"), ("entity","statement","relation"), "implemented", "https://www.wikidata.org", "Use statement references, qualifiers and temporal scope; structured data terms differ from media."),
    ("wordnet", ("language","lexical_semantics"), ("structured","text"), ("synset","lexical_relation"), "catalogue_only", "https://wordnet.princeton.edu", "Preserve sense IDs, relation types and licence notices."),
    ("wikipedia", ("facts","language","history","geography","science"), ("text","structured"), ("article","revision"), "implemented", "https://www.wikipedia.org", "Revision-pinned extracts only; attribution and share-alike obligations apply."),
    ("openstax", ("science","biology","chemistry","physics","mathematics"), ("text","image","tabular"), ("book","chapter","section"), "catalogue_only", "https://openstax.org", "Inspect book-specific licence and third-party content notices."),
    ("ncbi_pmc", ("science","biology","medicine"), ("text","image","tabular"), ("article","dataset"), "catalogue_only", "https://pmc.ncbi.nlm.nih.gov", "Select only articles with compatible per-article licences; open access alone is not a reuse licence."),
    ("arxiv", ("science","physics","mathematics","computer_science"), ("text","document"), ("paper","abstract","metadata"), "catalogue_only", "https://arxiv.org", "Paper-level licence and version review; preserve citations and avoid treating hypotheses as established facts."),
    ("openalex", ("science","research_metadata"), ("structured","text"), ("work","author","venue"), "catalogue_only", "https://openalex.org", "Research metadata and citation graph; full text rights are separate."),
    ("project_gutenberg", ("stories","literature","language","history","poetry"), ("text",), ("work","book","chapter"), "manual_review", "https://www.gutenberg.org", "Verify work-level public-domain status in intended jurisdiction and site terms."),
    ("common_voice", ("audio","speech","language"), ("audio","text","metadata"), ("recording","transcript","speaker_metadata"), "manual_review", "https://commonvoice.mozilla.org", "Use release-specific licence, speaker consent and demographic privacy controls."),
    ("librispeech", ("audio","speech","language"), ("audio","text"), ("recording","transcript"), "manual_review", "https://www.openslr.org/12", "Verify dataset licence and intended use; audio must remain paired with exact transcript and segment metadata."),
    ("voxpopuli", ("audio","speech","conversation","language"), ("audio","text","metadata"), ("recording","transcript","alignment"), "manual_review", "https://github.com/facebookresearch/voxpopuli", "Check release terms, source speech rights and language coverage."),
    ("clotho", ("audio","sound_understanding","language"), ("audio","text"), ("recording","caption"), "manual_review", "https://zenodo.org", "Audio-caption pairs; verify exact release licence and asset access."),
    ("audioset", ("audio","sound_understanding","facts"), ("audio","structured"), ("recording","ontology","label"), "manual_review", "https://research.google.com/audioset", "Labels are weak annotations; verify media access and rights independently."),
    ("vatex", ("video","language","vision"), ("video","text"), ("clip","caption","translation"), "manual_review", "https://vatex.org", "Use licensed video assets with aligned multilingual captions and timestamps."),
    ("webvid", ("video","language","vision"), ("video","text","metadata"), ("clip","caption"), "manual_review", "https://github.com/m-bain/webvid", "Metadata does not confer rights to source videos; do not assume video assets can be redistributed or trained on."),
    ("daily_dialog", ("conversation","language","social_reasoning"), ("text",), ("dialogue","turn","annotation"), "manual_review", "https://huggingface.co/datasets", "Check exact Hub dataset/revision and licence; retain speaker/turn structure."),
    ("openassistant", ("conversation","language","instruction"), ("text","structured"), ("dialogue","message","preference"), "manual_review", "https://huggingface.co/datasets", "Inspect dataset card, licence, annotation provenance and personal-data risk."),
    ("world_bank", ("facts","economics","geography","history"), ("tabular","text"), ("indicator","observation","metadata"), "implemented", "https://data.worldbank.org", "Preserve indicator definitions, units, country and observation date."),
    ("nasa", ("science","space","earth_science","facts"), ("tabular","image","video","metadata"), ("observation","product","metadata"), "catalogue_only", "https://data.nasa.gov", "Check product-specific rights, third-party restrictions and measurement metadata."),
    ("noaa", ("science","weather","climate","earth_science"), ("tabular","image","metadata"), ("observation","time_series","metadata"), "catalogue_only", "https://www.noaa.gov", "Preserve units, station, sensor and time metadata."),
    ("zenodo", ("science","research","audio","video","documents","engineering","arts"), ("text","audio","video","image","tabular","code"), ("dataset","record","media_asset","software"), "manual_review", "https://zenodo.org", "Versioned research records; review each record's licence, files, metadata and persistent DOI before use."),
    ("internet_archive", ("stories","literature","history","audio","video","documents"), ("text","audio","video","image","document"), ("book","recording","film","document"), "manual_review", "https://archive.org", "Item-level rights vary; availability or borrowing access is not training permission."),
    ("open_library", ("stories","literature","history","documents"), ("text","metadata"), ("work","edition","author"), "catalogue_only", "https://openlibrary.org", "Metadata discovery only; full text rights are separate."),
    ("common_crawl", ("language","facts","documents","web_research"), ("text","web","metadata"), ("web_page","crawl_record"), "manual_review", "https://commoncrawl.org", "Per-page rights, personal data, robots and provenance require filtering; do not bulk ingest."),
    ("europeana", ("history","arts","literature","facts","documents"), ("image","text","audio","video","metadata"), ("cultural_object","record","media_asset"), "manual_review", "https://www.europeana.eu", "Use item-level rights statements and retain institution/source attribution."),
    ("openaire", ("science","research_metadata","education"), ("structured","text","metadata"), ("publication","dataset","project"), "catalogue_only", "https://www.openaire.eu", "Research metadata discovery; full text and dataset reuse require separate rights checks."),
    ("kaggle", ("science","statistics","finance","business","agriculture","sports","transportation"), ("tabular","text","image","audio","video"), ("dataset","competition"), "manual_review", "https://www.kaggle.com/datasets", "Dataset-specific licence, competition rules and source provenance must be reviewed; credentials may be required."),
    ("openml", ("statistics","machine_learning","science","finance","health_research"), ("tabular","structured"), ("dataset","task","experiment"), "manual_review", "https://www.openml.org", "Versioned datasets and task metadata; verify licence, data quality and personal-data restrictions."),
)


PROVIDERS = {
    row[0]: ProviderSpec(row[0], row[1], row[2], row[3], row[4], row[5], row[6])
    for row in _PROVIDER_ROWS
}


def get_provider(provider_id: str) -> ProviderSpec:
    if not isinstance(provider_id, str) or provider_id not in PROVIDERS:
        raise GaifiaError("unknown learning data provider")
    return PROVIDERS[provider_id]


def providers_for_domain(domain: str, *, include_manual_review: bool = True) -> tuple[ProviderSpec, ...]:
    if not isinstance(domain, str) or not domain.strip():
        raise GaifiaError("domain must be non-empty text")
    rows = (p for p in PROVIDERS.values()
            if domain.casefold() in p.domains
            and (include_manual_review or p.adapter_status != "manual_review"))
    return tuple(sorted(rows, key=lambda p: (p.adapter_status != "implemented", p.provider_id)))


def providers_for_modality(modality: str) -> tuple[ProviderSpec, ...]:
    if not isinstance(modality, str) or not modality.strip():
        raise GaifiaError("modality must be non-empty text")
    return tuple(sorted(
        (p for p in PROVIDERS.values() if modality.casefold() in p.modalities),
        key=lambda p: (p.adapter_status != "implemented", p.provider_id),
    ))


def provider_domains() -> tuple[str, ...]:
    return tuple(sorted({domain for p in PROVIDERS.values() for domain in p.domains}))


__all__ = ["PROVIDERS", "ProviderSpec", "get_provider", "provider_domains",
           "providers_for_domain", "providers_for_modality"]
