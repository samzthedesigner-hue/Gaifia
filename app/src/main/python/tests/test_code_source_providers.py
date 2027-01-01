import unittest

from gaifia.core import GaifiaError
from gaifia.code_source_providers import CodeSourcePin, _safe_path


class CodeSourceProviderTests(unittest.TestCase):
    def test_github_pin_requires_full_commit_and_reviewed_license(self):
        pin = CodeSourcePin("github", "owner/repo", "a" * 40, "MIT",
                            "https://github.com/owner/repo")
        self.assertEqual(pin.revision, "a" * 40)
        with self.assertRaises(GaifiaError):
            CodeSourcePin("github", "owner/repo", "main", "MIT", "https://github.com/owner/repo")

    def test_gitlab_pin_requires_project_and_license(self):
        pin = CodeSourcePin("gitlab", "group/project", "b" * 40, "Apache-2.0",
                            "https://gitlab.com/group/project")
        self.assertEqual(pin.provider, "gitlab")
        with self.assertRaises(GaifiaError):
            CodeSourcePin("gitlab", "", "b" * 40, "", "")

    def test_software_heritage_requires_content_swhid_for_raw_content(self):
        pin = CodeSourcePin("software_heritage", "origin", "swh:1:cnt:" + "c" * 40,
                            "BSD-3-Clause", "https://archive.softwareheritage.org")
        self.assertTrue(pin.revision.startswith("swh:1:cnt:"))
        with self.assertRaises(GaifiaError):
            CodeSourcePin("software_heritage", "origin", "latest", "MIT", "")

    def test_safe_source_paths_reject_traversal_secrets_and_vendor(self):
        self.assertEqual(_safe_path("src/main.py"), "src/main.py")
        for path in ("../secret.py", ".env", "vendor/lib.py", "node_modules/a.js",
                     "credentials.json", "binary.exe"):
            with self.subTest(path=path):
                with self.assertRaises(GaifiaError):
                    _safe_path(path)

    def test_code_source_never_executes_files(self):
        import gaifia.code_source_providers as module
        self.assertFalse(hasattr(module, "exec_code"))
        self.assertFalse(hasattr(module, "run_repository"))


if __name__ == "__main__":
    unittest.main()


def test_code_file_to_curriculum_row_preserves_pin_and_digest():
    import hashlib
    from gaifia.code_source_providers import CodeSourceFile, code_file_to_curriculum_row
    pin = CodeSourcePin("github", "owner/repo", "d" * 40, "MIT",
                        "https://github.com/owner/repo")
    source = "def main(): pass\\n"
    file = CodeSourceFile(pin, "main.py", source,
                          hashlib.sha256(source.encode()).hexdigest(),
                          len(source.encode()))
    row = code_file_to_curriculum_row(file, language="python")
    assert row["provider"] == "github"
    assert row["revision"] == "d" * 40
    assert row["sha256"] == file.sha256
