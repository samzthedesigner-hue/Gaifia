import unittest

from gaifia.core import GaifiaError
from gaifia.dataset_provider_registry import (
    PROVIDERS, get_provider, provider_domains, providers_for_domain,
    providers_for_modality,
)


class DatasetProviderRegistryTests(unittest.TestCase):
    def test_registry_covers_code_forges_and_software_heritage(self):
        for name in ("github", "gitlab", "software_heritage", "bitbucket", "codeberg", "sourcehut"):
            with self.subTest(provider=name):
                self.assertIn("programming", get_provider(name).domains)

    def test_codeberg_is_an_implemented_code_source_adapter(self):
        codeberg = get_provider("codeberg")
        self.assertEqual(codeberg.adapter_status, "implemented")
        self.assertIn("programming", codeberg.domains)

    def test_world_bank_is_an_implemented_observation_provider(self):
        self.assertEqual(get_provider("world_bank").adapter_status, "implemented")
        self.assertIn("economics", get_provider("world_bank").domains)

    def test_wikidata_and_wikipedia_are_implemented_knowledge_sources(self):
        self.assertEqual(get_provider("wikidata").adapter_status, "implemented")
        self.assertEqual(get_provider("wikipedia").adapter_status, "implemented")

    def test_huggingface_is_cross_domain_not_code_only(self):
        hf = get_provider("huggingface")
        for domain in ("language", "facts", "conversation", "stories", "poetry",
                       "programming", "mathematics", "science", "audio", "video"):
            self.assertIn(domain, hf.domains)

    def test_audio_and_video_have_distinct_modality_sources(self):
        audio = {p.provider_id for p in providers_for_modality("audio")}
        video = {p.provider_id for p in providers_for_modality("video")}
        self.assertTrue({"common_voice", "librispeech", "voxpopuli"} <= audio)
        self.assertTrue({"vatex", "webvid"} <= video)
        self.assertNotIn("vatex", audio)

    def test_domain_lookup_prefers_implemented_adapters(self):
        rows = providers_for_domain("programming")
        self.assertIn("huggingface", [p.provider_id for p in rows])
        self.assertIn("github", [p.provider_id for p in rows])
        filtered = providers_for_domain("programming", include_manual_review=False)
        self.assertTrue(all(p.adapter_status != "manual_review" for p in filtered))

    def test_unknown_provider_fails_closed(self):
        with self.assertRaises(GaifiaError):
            get_provider("unknown-provider")

    def test_domain_catalogue_is_nonempty_and_stable(self):
        self.assertGreaterEqual(len(provider_domains()), 20)
        self.assertGreaterEqual(len(PROVIDERS), 20)


if __name__ == "__main__":
    unittest.main()


    def test_huggingface_domain_catalogue_covers_additional_human_and_technical_domains(self):
        from gaifia.remote_dataset_stream import _HF_DOMAIN_TERMS
        required = {"linguistics", "multilingual", "translation", "education", "law",
                    "finance", "agriculture", "environment", "engineering", "robotics",
                    "cybersecurity", "statistics", "materials_science", "energy",
                    "philosophy", "accessibility", "sports", "transportation"}
        self.assertTrue(required.issubset(_HF_DOMAIN_TERMS))

    def test_additional_research_and_public_data_hosts_are_catalogued(self):
        for name in ("zenodo", "internet_archive", "open_library", "common_crawl",
                     "europeana", "openaire", "kaggle", "openml"):
            self.assertIn(name, PROVIDERS)


    def test_all_codevault_code_sources_are_registered(self):
        required = {"github", "gitlab", "huggingface", "huggingface_code_datasets",
                    "codeberg", "software_heritage", "sourceforge", "fdroid", "codevault"}
        self.assertTrue(required.issubset(PROVIDERS))
        for provider in required:
            self.assertIn("programming", PROVIDERS[provider].domains)

    def test_sourceforge_and_fdroid_are_not_misrepresented_as_full_file_adapters(self):
        self.assertEqual(get_provider("sourceforge").adapter_status, "metadata_only")
        self.assertEqual(get_provider("fdroid").adapter_status, "metadata_only")
