import hashlib
import unittest

from gaifia.code_source_providers import CodeSourcePin
from gaifia.core import GaifiaError
from gaifia.provider_curriculum import ProviderReview
from gaifia.provider_training_pipeline import prepare_code_source_batch


class CodeSourceBatchTests(unittest.TestCase):
    def test_pinned_code_files_enter_the_common_typed_intake(self):
        pin = CodeSourcePin("github", "owner/repo", "a" * 40, "MIT",
                            "https://github.com/owner/repo")
        source = "def add(a, b):\\n    return a + b\\n"
        row = {
            "provider": "github", "repository": "owner/repo",
            "revision": pin.revision, "license_id": "MIT",
            "path": "src/add.py", "language": "python", "source": source,
            "sha256": hashlib.sha256(source.encode()).hexdigest(),
            "group_id": "owner/repo",
        }
        review = ProviderReview(
            "owner/repo", pin.revision, "MIT", "owner", "review-1",
            True, True, True, True, True,
        )
        batch = prepare_code_source_batch(pin=pin, source_rows=[row], review=review)
        self.assertEqual(batch.rows_accepted, 1)
        import json
        payload = json.loads(batch.normalized_rows[0]["content"])
        self.assertEqual(payload["task_type"], "code_artifact")
        self.assertEqual(payload["revision"], pin.revision)
        self.assertEqual(payload["repository"], "owner/repo")

    def test_code_batch_rejects_review_for_another_revision(self):
        pin = CodeSourcePin("gitlab", "group/project", "b" * 40, "Apache-2.0",
                            "https://gitlab.com/group/project")
        review = ProviderReview(
            "group/project", "c" * 40, "Apache-2.0", "owner", "review-2",
            True, True, True, True, True,
        )
        with self.assertRaises(GaifiaError):
            prepare_code_source_batch(pin=pin, source_rows=[], review=review)


if __name__ == "__main__":
    unittest.main()
