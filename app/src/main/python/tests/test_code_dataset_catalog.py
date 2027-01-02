import unittest

from gaifia.code_dataset_catalog import CODE_DATASET_SEEDS, code_dataset_seed
from gaifia.core import GaifiaError


class CodeDatasetCatalogTests(unittest.TestCase):
    def test_catalogue_covers_multiple_software_competencies(self):
        competencies = {item for seed in CODE_DATASET_SEEDS for item in seed.competencies}
        for item in ("repository_code", "code_search", "python_problem_solving",
                     "competitive_programming", "debugging", "code_review"):
            self.assertIn(item, competencies)

    def test_seeds_are_discovery_hints_not_preapproved_training_data(self):
        self.assertTrue(all(seed.status == "discovery_required" for seed in CODE_DATASET_SEEDS))

    def test_unknown_seed_rejected(self):
        with self.assertRaises(GaifiaError):
            code_dataset_seed("unknown/dataset")


if __name__ == "__main__":
    unittest.main()
